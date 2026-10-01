"""Append-only resolution ledger (JSONL) and its replay.

Writes are fsync'd and serialized with an exclusive flock on the ledger file
itself, so concurrent approvals cannot interleave and a check-then-append can
be made atomic by holding `Ledger.locked()` around it. Lines are never
rewritten or deleted. Proposal state is derived by `replay()`.
"""
from __future__ import annotations

import fcntl
import json
import os
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

EVENT_TYPES = ("proposed", "approved", "rejected", "withdrawn")


class LedgerError(Exception):
    """An impossible event sequence (e.g. approving a non-pending proposal)."""


def norm_name(name: str) -> str:
    """Case- and whitespace-insensitive identity comparison key."""
    return " ".join((name or "").split()).casefold()


def clean_name(name: str) -> str:
    return " ".join((name or "").split())


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix: str = "") -> str:
    return prefix + uuid.uuid4().hex[:12]


class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        self._fd = None

    @contextmanager
    def locked(self):
        """Exclusive lock held across a read-validate-append sequence."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self._fd = fd
            yield self
        finally:
            self._fd = None
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    @staticmethod
    def _parse(text: str) -> list[dict]:
        events = []
        for ln, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise LedgerError(f"ledger line {ln} is not valid JSON: {e}")
        return events

    def read_events(self) -> list[dict]:
        """Reads all events. Inside `locked()` it reads through the held fd (a
        second flock from this process would deadlock); otherwise it takes a
        shared lock so it never sees a half-written line."""
        if self._fd is not None:
            size = os.fstat(self._fd).st_size
            chunks, off = [], 0
            while off < size:
                b = os.pread(self._fd, size - off, off)
                if not b:
                    break
                chunks.append(b)
                off += len(b)
            return self._parse(b"".join(chunks).decode("utf-8"))
        if not self.path.exists():
            return []
        with open(self.path, "r", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_SH)
            try:
                return self._parse(f.read())
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def append(self, proposal_id: str, type: str, by: str, comment: str | None = None,
               payload: dict | None = None) -> dict:
        """Append one event. Must be called inside `locked()` (so the caller's
        validation and the write are atomic)."""
        if self._fd is None:
            raise LedgerError("append() requires the ledger lock (use `with ledger.locked():`)")
        if type not in EVENT_TYPES:
            raise LedgerError(f"unknown event type {type!r}")
        ev = {"event_id": new_id("ev-"), "proposal_id": proposal_id, "type": type,
              "at": utc_now(), "by": clean_name(by), "comment": comment}
        if payload is not None:
            ev["payload"] = payload
        data = (json.dumps(ev, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
        os.write(self._fd, data)  # single write on an O_APPEND fd
        os.fsync(self._fd)
        return ev


def replay(events: list[dict]) -> dict[str, dict]:
    """Derives proposal state (insertion-ordered by proposal time). Raises
    LedgerError on an impossible sequence."""
    props: dict[str, dict] = {}
    for ev in events:
        pid, typ = ev.get("proposal_id"), ev.get("type")
        if typ == "proposed":
            if pid in props:
                raise LedgerError(f"proposal {pid} proposed twice")
            pl = ev.get("payload") or {}
            props[pid] = {
                "proposal_id": pid, "kind": pl.get("kind"), "key": pl.get("key"),
                "resolution": pl.get("resolution"), "evidence": pl.get("evidence"),
                "status": "pending", "proposed_by": ev["by"], "proposed_at": ev["at"],
                "comment": ev.get("comment"), "previous": pl.get("previous"),
                "affected_rows": pl.get("affected_rows", 0),
                "_derived": pl.get("derived") or {},
                "_province_mismatch_ack": bool(pl.get("province_mismatch_ack")),
            }
            continue
        if typ not in ("approved", "rejected", "withdrawn"):
            raise LedgerError(f"unknown event type {typ!r}")
        p = props.get(pid)
        if p is None:
            raise LedgerError(f"{typ} event for unknown proposal {pid}")
        if p["status"] != "pending":
            raise LedgerError(f"cannot {typ[:-1] if typ != 'withdrawn' else 'withdraw'} proposal {pid}: "
                              f"status is {p['status']}, not pending")
        if typ == "approved" and norm_name(ev["by"]) == norm_name(p["proposed_by"]):
            raise LedgerError(f"proposal {pid} cannot be approved by its proposer")
        if typ == "withdrawn" and norm_name(ev["by"]) != norm_name(p["proposed_by"]):
            raise LedgerError(f"proposal {pid} can only be withdrawn by its proposer")
        p["status"] = typ
        p["decided_by"] = ev["by"]
        p["decided_at"] = ev["at"]
        if ev.get("comment"):
            p["decision_comment"] = ev["comment"]
    return props
