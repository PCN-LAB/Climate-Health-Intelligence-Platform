#!/usr/bin/env python3
"""Synthetic load generator for the CHIP Kafka benchmark.

Produces realistic-shaped messages to the CHIP per-source topics
(nih_idsr, pmd_weather, ndma_sitrep, hospital_feed) at a configurable rate.

Purpose (docs/DECISION-ingestion-and-forecast-architecture.md Sec1.3): explicitly
simulate what N concurrent hospital-like sources pushing data would look like, so
the benchmark is real and reproducible *before* an actual hospital connection
exists. Each simulated "source" runs as its own producer thread/facility id, all
publishing to the same topic concurrently -- this is the shape a real multi-facility
hospital rollout would take.

Message schemas are representative stand-ins (district, timestamp, disease category,
count) validated against pipeline/kafka/schemas/*.schema.json -- they do not need to
match the full gold-panel schema.

Usage:
    python3 load_generator.py --topic hospital_feed --rate 500 --duration 30 --sources 20
    python3 load_generator.py --topic all --rate 100 --duration 60 --sources 5 --no-validate

Rate is total messages/sec across all simulated sources combined (divided evenly).
"""
from __future__ import annotations

import argparse
import json
import random
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta

from kafka import KafkaProducer

from schema_validation import validate, TOPICS as ALL_TOPICS

DISTRICTS = [
    "Lahore", "Karachi East", "Karachi West", "Islamabad", "Rawalpindi",
    "Faisalabad", "Multan", "Peshawar", "Quetta", "Hyderabad",
    "Gujranwala", "Sialkot", "Bahawalpur", "Sargodha", "Sukkur",
    "Larkana", "Mardan", "Abbottabad", "Dera Ghazi Khan", "Muzaffargarh",
]

DISEASE_CATEGORIES = [
    "AWD (Acute Watery Diarrhoea)", "Dengue Fever", "Malaria", "ARI",
    "Typhoid", "Measles", "Acute Flaccid Paralysis", "Cholera",
]

EVENT_TYPES = ["flood", "heatwave", "displacement", "disease_outbreak", "other"]
SEVERITIES = ["low", "medium", "high", "critical"]
VALUE_STATUSES = ["reported", "reported", "reported", "not_reported", "rank_censored"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _epiweek_now() -> str:
    now = datetime.now(timezone.utc)
    iso = now.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def make_message(topic: str, source_id: str) -> dict:
    if topic == "nih_idsr":
        return {
            "schema_version": 1,
            "message_id": str(uuid.uuid4()),
            "produced_at": _now_iso(),
            "district": random.choice(DISTRICTS),
            "epiweek": _epiweek_now(),
            "disease_category": random.choice(DISEASE_CATEGORIES),
            "count": random.randint(0, 250),
            "value_status": random.choice(VALUE_STATUSES),
        }
    if topic == "pmd_weather":
        return {
            "schema_version": 1,
            "message_id": str(uuid.uuid4()),
            "produced_at": _now_iso(),
            "district": random.choice(DISTRICTS),
            "date": datetime.now(timezone.utc).date().isoformat(),
            "temp_c": round(random.uniform(5, 45), 1),
            "precip_mm": round(random.expovariate(1 / 3.0), 2),
        }
    if topic == "ndma_sitrep":
        return {
            "schema_version": 1,
            "message_id": str(uuid.uuid4()),
            "produced_at": _now_iso(),
            "district": random.choice(DISTRICTS),
            "date": datetime.now(timezone.utc).date().isoformat(),
            "event_type": random.choice(EVENT_TYPES),
            "severity": random.choice(SEVERITIES),
            "affected_population": random.choice([None, random.randint(10, 50000)]),
        }
    if topic == "hospital_feed":
        return {
            "schema_version": 1,
            "message_id": str(uuid.uuid4()),
            "produced_at": _now_iso(),
            "facility_id": source_id,
            "district": random.choice(DISTRICTS),
            "timestamp": _now_iso(),
            "disease_category": random.choice(DISEASE_CATEGORIES),
            "count": random.randint(0, 40),
        }
    if topic == "chip_bench_scalability":
        # Ephemeral topic used only by benchmark.py's partition-count scalability
        # sweep -- not one of the 4 real CHIP source topics, so it reuses the
        # hospital_feed-shaped payload as a representative stand-in load.
        return {
            "schema_version": 1,
            "message_id": str(uuid.uuid4()),
            "produced_at": _now_iso(),
            "facility_id": source_id,
            "district": random.choice(DISTRICTS),
            "timestamp": _now_iso(),
            "disease_category": random.choice(DISEASE_CATEGORIES),
            "count": random.randint(0, 40),
        }
    raise ValueError(f"unknown topic {topic!r}")


def producer_worker(
    topic: str,
    source_id: str,
    rate_per_sec: float,
    duration_s: float,
    bootstrap: str,
    do_validate: bool,
    stats: dict,
    stats_lock: threading.Lock,
) -> None:
    producer = KafkaProducer(
        bootstrap_servers=bootstrap,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8") if k else None,
        linger_ms=5,
        acks=1,
    )
    interval = 1.0 / rate_per_sec if rate_per_sec > 0 else 0
    deadline = time.monotonic() + duration_s
    sent = 0
    errors = 0
    try:
        while time.monotonic() < deadline:
            msg = make_message(topic, source_id)
            if do_validate:
                validate(topic, msg)
            key = msg.get("district", source_id)
            send_ts = time.time()
            msg["_bench_send_ts"] = send_ts  # benchmark-only field, stripped by strict consumers
            try:
                producer.send(topic, key=key, value=msg)
                sent += 1
            except Exception:
                errors += 1
            if interval:
                time.sleep(interval)
        producer.flush(timeout=10)
    finally:
        producer.close(timeout=10)
    with stats_lock:
        stats["sent"] = stats.get("sent", 0) + sent
        stats["errors"] = stats.get("errors", 0) + errors


def run(topic: str, total_rate: float, duration_s: float, n_sources: int, bootstrap: str, do_validate: bool) -> dict:
    per_source_rate = total_rate / n_sources
    stats: dict = {}
    lock = threading.Lock()
    threads = []
    start = time.monotonic()
    for i in range(n_sources):
        source_id = f"{topic}-source-{i:03d}"
        t = threading.Thread(
            target=producer_worker,
            args=(topic, source_id, per_source_rate, duration_s, bootstrap, do_validate, stats, lock),
            daemon=True,
        )
        threads.append(t)
        t.start()
    for t in threads:
        t.join()
    elapsed = time.monotonic() - start
    sent = stats.get("sent", 0)
    return {
        "topic": topic,
        "n_sources": n_sources,
        "requested_rate_msgs_per_sec": total_rate,
        "elapsed_s": elapsed,
        "sent": sent,
        "errors": stats.get("errors", 0),
        "achieved_rate_msgs_per_sec": sent / elapsed if elapsed > 0 else 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topic", required=True, choices=list(ALL_TOPICS) + ["all"], help="target topic, or 'all'")
    ap.add_argument("--rate", type=float, default=100.0, help="total target messages/sec across all sources")
    ap.add_argument("--duration", type=float, default=30.0, help="seconds to run")
    ap.add_argument("--sources", type=int, default=10, help="number of simulated concurrent hospital-like sources")
    ap.add_argument("--bootstrap-server", default="localhost:29092")
    ap.add_argument("--no-validate", action="store_true", help="skip jsonschema validation before send (max throughput)")
    args = ap.parse_args()

    topics = list(ALL_TOPICS) if args.topic == "all" else [args.topic]
    results = []
    for topic in topics:
        print(f"[load_generator] producing to {topic}: rate={args.rate}/s duration={args.duration}s sources={args.sources}")
        r = run(topic, args.rate, args.duration, args.sources, args.bootstrap_server, not args.no_validate)
        print(json.dumps(r, indent=2))
        results.append(r)

    print(json.dumps({"results": results}, indent=2))


if __name__ == "__main__":
    main()
