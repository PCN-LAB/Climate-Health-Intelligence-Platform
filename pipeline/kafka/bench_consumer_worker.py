#!/usr/bin/env python3
"""Standalone consumer process used by benchmark.py's recovery test.

Consumes `--topic` as part of consumer group `--group-id`, committing the offset
synchronously after every message so a SIGKILL mid-run never loses the commit for a
message that wasn't actually appended to the output log. Appends
"<seq>,<recv_epoch_s>,<partition>,<offset>" lines to `--out`, flushing every line so
a killed process's partial output survives.

Exits after consuming `--max-messages` messages or after 15s of silence (topic
drained). Run as a separate OS process (not a thread) specifically so it can be
SIGKILLed to simulate a genuine consumer crash, independent of the orchestrating
benchmark.py process.
"""
from __future__ import annotations

import argparse
import json
import time

from kafka import KafkaConsumer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", required=True)
    ap.add_argument("--group-id", required=True)
    ap.add_argument("--bootstrap-server", default="localhost:29092")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-messages", type=int, default=10**9)
    ap.add_argument("--report-first-message-ts", action="store_true")
    ap.add_argument("--consumer-timeout-ms", type=int, default=30000)
    args = ap.parse_args()

    consumer = KafkaConsumer(
        args.topic,
        bootstrap_servers=args.bootstrap_server,
        group_id=args.group_id,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
        # Short session/heartbeat so a killed consumer is evicted from the group
        # quickly (default 10s session timeout otherwise makes a fast restart's
        # rebalance stall waiting for the dead member to be declared gone).
        session_timeout_ms=6000,
        heartbeat_interval_ms=2000,
        consumer_timeout_ms=args.consumer_timeout_ms,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )

    consumed = 0
    reported_first = False
    with open(args.out, "a", buffering=1) as f:
        for record in consumer:
            recv_ts = time.time()
            if args.report_first_message_ts and not reported_first:
                print(f"FIRST_MESSAGE_TS={recv_ts}", flush=True)
                reported_first = True
            seq = record.value.get("_bench_seq", "")
            f.write(f"{seq},{recv_ts},{record.partition},{record.offset}\n")
            f.flush()
            consumer.commit()  # synchronous, per-message -- exact-once bookkeeping for the benchmark
            consumed += 1
            if consumed >= args.max_messages:
                break

    consumer.close()


if __name__ == "__main__":
    main()
