#!/usr/bin/env python3
"""CHIP Kafka benchmark suite.

Implements the four measurements required by
docs/DECISION-ingestion-and-forecast-architecture.md Sec1.3:

  1. throughput   - sustained messages/sec per topic (producer- and consumer-observed).
  2. latency      - p50/p99 ingestion-to-consumable latency (produce -> first time a
                    consumer can read it), measured from the embedded `_bench_send_ts`
                    field the load generator stamps on every message.
  3. scalability  - partition count (1, 3, 6) vs. throughput, on a dedicated
                    `chip_bench_scalability` topic so the sweep doesn't permanently
                    alter the 4 real CHIP source topics' partition counts.
  4. recovery     - kill a consumer mid-drain of a static backlog, restart it,
                    confirm it resumes from the correct committed offset with no
                    data loss or duplication, and measure recovery time.

Run against a broker already up via `docker-compose.yml` (default bootstrap
localhost:29092, the PLAINTEXT_HOST listener).

Usage:
    python3 benchmark.py throughput --topic hospital_feed --rate 500 --duration 20 --sources 10 --consumers 3
    python3 benchmark.py scalability --rate 800 --duration 15
    python3 benchmark.py recovery --n-messages 3000 --kill-after 1200
    python3 benchmark.py all   # runs a reasonable default sweep of all of the above, writes results.json
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
from statistics import mean

from kafka import KafkaConsumer, KafkaProducer
from kafka.admin import KafkaAdminClient, NewTopic

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from load_generator import run as lg_run  # noqa: E402

BOOTSTRAP = "localhost:29092"
HERE = os.path.dirname(os.path.abspath(__file__))


def percentile(sorted_vals, p):
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * (p / 100)
    f, c = int(k), min(int(k) + 1, len(sorted_vals) - 1)
    if f == c:
        return sorted_vals[f]
    return sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


# ---------------------------------------------------------------------------
# 1 & 2: throughput + latency
# ---------------------------------------------------------------------------

def _consume_worker(topic, group_id, bootstrap, stop_event, latencies, counts, lock, idx):
    consumer = KafkaConsumer(
        topic,
        bootstrap_servers=bootstrap,
        group_id=group_id,
        # "latest": this is a fresh group_id per test run (uuid-suffixed) and the
        # consumer subscribes ~2s before the producer starts, so "latest" measures
        # only this run's messages -- "earliest" would also replay any backlog left
        # by prior smoke-tests/runs on a long-retention topic, inflating both the
        # consumed count and the latency percentiles with stale messages.
        auto_offset_reset="latest",
        enable_auto_commit=True,
        auto_commit_interval_ms=1000,
        consumer_timeout_ms=1000,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    local_latencies = []
    local_count = 0
    idle_polls = 0
    try:
        while True:
            batch = consumer.poll(timeout_ms=500, max_records=500)
            if not batch:
                idle_polls += 1
                if stop_event.is_set() and idle_polls >= 8:
                    break
                continue
            idle_polls = 0
            for tp, records in batch.items():
                for r in records:
                    recv_ts = time.time()
                    send_ts = r.value.get("_bench_send_ts")
                    if send_ts is not None:
                        local_latencies.append(recv_ts - send_ts)
                    local_count += 1
    finally:
        consumer.close()
    with lock:
        latencies.extend(local_latencies)
        counts[idx] = local_count


def throughput_latency_test(topic, rate, duration, n_sources, n_consumers, bootstrap=BOOTSTRAP, group_prefix="bench"):
    group_id = f"{group_prefix}-{topic}-{uuid.uuid4().hex[:8]}"
    stop_event = threading.Event()
    latencies: list = []
    counts = [0] * n_consumers
    lock = threading.Lock()

    consumer_threads = [
        threading.Thread(target=_consume_worker, args=(topic, group_id, bootstrap, stop_event, latencies, counts, lock, i), daemon=True)
        for i in range(n_consumers)
    ]
    for t in consumer_threads:
        t.start()
    # Let the consumer group fully rebalance and resolve "latest" offsets per
    # partition before producing. A multi-member group join is not instantaneous;
    # producing too soon after subscribe() races the rebalance and silently drops
    # messages sent before each consumer's partition assignment (and its "latest"
    # offset reset) actually completes.
    time.sleep(8)

    t0 = time.monotonic()
    produce_result = lg_run(topic, rate, duration, n_sources, bootstrap, do_validate=False)
    produce_elapsed = time.monotonic() - t0

    time.sleep(4)  # drain grace: let consumers catch up on any producer-side lag before stopping
    stop_event.set()
    for t in consumer_threads:
        t.join(timeout=30)

    total_consumed = sum(counts)
    latencies.sort()
    result = {
        "topic": topic,
        "n_producer_sources": n_sources,
        "n_consumers": n_consumers,
        "requested_rate": rate,
        "produce_elapsed_s": produce_elapsed,
        "messages_sent": produce_result["sent"],
        "producer_achieved_rate_msgs_per_sec": produce_result["achieved_rate_msgs_per_sec"],
        "messages_consumed": total_consumed,
        "consumer_observed_throughput_msgs_per_sec": total_consumed / produce_elapsed if produce_elapsed > 0 else 0,
        "latency_p50_s": percentile(latencies, 50),
        "latency_p99_s": percentile(latencies, 99),
        "latency_mean_s": mean(latencies) if latencies else None,
        "latency_samples": len(latencies),
    }
    return result


# ---------------------------------------------------------------------------
# 3: scalability curve
# ---------------------------------------------------------------------------

SCALABILITY_TOPIC = "chip_bench_scalability"


def ensure_bench_topic(partitions, bootstrap=BOOTSTRAP):
    admin = KafkaAdminClient(bootstrap_servers=bootstrap)
    try:
        existing = admin.list_topics()
        if SCALABILITY_TOPIC not in existing:
            admin.create_topics([
                NewTopic(
                    name=SCALABILITY_TOPIC,
                    num_partitions=partitions,
                    replication_factor=1,
                    topic_configs={
                        "retention.ms": str(3 * 24 * 60 * 60 * 1000),
                        "retention.bytes": str(256 * 1024 * 1024),
                        "cleanup.policy": "delete",
                    },
                )
            ])
        else:
            from kafka.admin import NewPartitions
            admin.create_partitions({SCALABILITY_TOPIC: NewPartitions(total_count=partitions)})
    except Exception as e:
        msg = str(e)
        if "already has" not in msg and "not be an increase" not in msg:
            print(f"[scalability] topic setup note: {e}", file=sys.stderr)
    finally:
        admin.close()


def _drain_worker(topic, group_id, bootstrap, counter, lock, stop_after_idle_s=25):
    # 25s of post-message silence before giving up: with >1 consumer in a fresh
    # group, the initial JoinGroup/SyncGroup rebalance (all members starting near-
    # simultaneously) can itself take several seconds before the first record is
    # ever fetched -- a short consumer_timeout_ms was observed to expire during that
    # rebalance window and report a false "0 messages drained".
    consumer = KafkaConsumer(
        topic,
        bootstrap_servers=bootstrap,
        group_id=group_id,
        auto_offset_reset="earliest",
        enable_auto_commit=True,
        consumer_timeout_ms=int(stop_after_idle_s * 1000),
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
    )
    n = 0
    for _ in consumer:
        n += 1
    consumer.close()
    with lock:
        counter["consumed"] = counter.get("consumed", 0) + n


def scalability_drain_sweep(partition_counts, backlog_size=30000, bootstrap=BOOTSTRAP):
    """Isolates consumer-side parallelism from the producer harness's own (GIL-bound)
    throughput ceiling: pre-load a fixed backlog on a freshly (re)created topic with
    exactly `p` partitions, then time how long `p` consumers take to fully drain it.
    This is the "partition count vs. throughput" curve -- it answers "how much does
    adding partitions help downstream consumption scale", independent of how fast our
    one Python process can produce.
    """
    admin = KafkaAdminClient(bootstrap_servers=bootstrap)
    results = []
    for p in partition_counts:
        try:
            admin.delete_topics([SCALABILITY_TOPIC])
            time.sleep(2)
        except Exception:
            pass
        admin.create_topics([
            NewTopic(
                name=SCALABILITY_TOPIC, num_partitions=p, replication_factor=1,
                topic_configs={
                    "retention.ms": str(3 * 24 * 60 * 60 * 1000),
                    "retention.bytes": str(256 * 1024 * 1024),
                    "cleanup.policy": "delete",
                },
            )
        ])
        time.sleep(2)

        # Produce a fixed-duration backlog flat-out (rate requested far above the
        # harness's known ~2.6k msg/s ceiling, so achieved throughput is whatever the
        # producer side can actually sustain); the *actual* sent count (not
        # backlog_size) is what we drain and measure against.
        backlog_duration_s = 20.0
        t0 = time.monotonic()
        produce_result = lg_run(SCALABILITY_TOPIC, 50000, backlog_duration_s, max(p, 1), bootstrap, do_validate=False)
        produce_elapsed = time.monotonic() - t0

        # Drain with p consumers in one group, fresh group id.
        group_id = f"drain-{p}-{uuid.uuid4().hex[:8]}"
        counter = {}
        lock = threading.Lock()
        threads = [threading.Thread(target=_drain_worker, args=(SCALABILITY_TOPIC, group_id, bootstrap, counter, lock), daemon=True) for _ in range(p)]
        t1 = time.monotonic()
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        drain_elapsed = time.monotonic() - t1

        consumed = counter.get("consumed", 0)
        result = {
            "partitions": p,
            "n_consumers": p,
            "backlog_produced": produce_result["sent"],
            "produce_elapsed_s": produce_elapsed,
            "drain_elapsed_s": drain_elapsed,
            "messages_drained": consumed,
            "drain_throughput_msgs_per_sec": consumed / drain_elapsed if drain_elapsed > 0 else 0,
        }
        print(json.dumps(result, indent=2))
        results.append(result)
    admin.close()
    return results


def scalability_sweep(partition_counts, rate, duration, bootstrap=BOOTSTRAP):
    # Kafka partition counts can only increase, never decrease, on a live topic --
    # the caller must pass partition_counts in ascending order (e.g. 1,3,6). This
    # sweep does NOT delete/recreate the topic between steps, so re-running it
    # against a topic left over at a higher partition count from a prior run
    # will fail loudly here rather than silently benchmarking the wrong count.
    if list(partition_counts) != sorted(partition_counts):
        raise ValueError(f"partition_counts must be ascending (Kafka can't shrink partitions): {partition_counts}")
    results = []
    for p in partition_counts:
        ensure_bench_topic(p, bootstrap)
        time.sleep(2)
        r = throughput_latency_test(SCALABILITY_TOPIC, rate, duration, n_sources=max(p, 1), n_consumers=p, bootstrap=bootstrap, group_prefix=f"scale{p}")
        r["partitions"] = p
        results.append(r)
        print(json.dumps(r, indent=2))
    return results


# ---------------------------------------------------------------------------
# 4: failure / replay recovery
# ---------------------------------------------------------------------------

RECOVERY_TOPIC = "chip_bench_recovery"


def _reset_recovery_topic(bootstrap=BOOTSTRAP):
    """Delete-and-recreate the recovery bench topic so the backlog is exactly the
    n_messages we produce, with no leftover messages from earlier throughput/
    scalability runs (hospital_feed, the real placeholder topic, accumulates those
    and would silently corrupt the sequential seq-based loss/dup check below)."""
    admin = KafkaAdminClient(bootstrap_servers=bootstrap)
    try:
        admin.delete_topics([RECOVERY_TOPIC])
        time.sleep(2)
    except Exception:
        pass
    admin.create_topics([
        NewTopic(
            name=RECOVERY_TOPIC, num_partitions=3, replication_factor=1,
            topic_configs={
                "retention.ms": str(3 * 24 * 60 * 60 * 1000),
                "retention.bytes": str(256 * 1024 * 1024),
                "cleanup.policy": "delete",
            },
        )
    ])
    time.sleep(2)
    admin.close()


def _produce_sequential_backlog(topic, n_messages, bootstrap=BOOTSTRAP):
    producer = KafkaProducer(
        bootstrap_servers=bootstrap,
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
        key_serializer=lambda k: k.encode("utf-8"),
    )
    for seq in range(n_messages):
        msg = {
            "schema_version": 1,
            "message_id": str(uuid.uuid4()),
            "produced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "facility_id": "recovery-bench-facility",
            "district": "Lahore",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "disease_category": "ARI",
            "count": 1,
            "_bench_seq": seq,
        }
        producer.send(topic, key=str(seq % 3), value=msg)
    producer.flush(timeout=30)
    producer.close(timeout=10)


def recovery_test(n_messages=3000, kill_after=1200, bootstrap=BOOTSTRAP, out_dir=None):
    out_dir = out_dir or HERE
    group_id = f"recovery-bench-{uuid.uuid4().hex[:8]}"
    consumed_log = os.path.join(out_dir, f"_recovery_consumed_{group_id}.log")
    worker_script = os.path.join(HERE, "bench_consumer_worker.py")

    _reset_recovery_topic(bootstrap)
    print(f"[recovery] producing {n_messages} sequential messages to {RECOVERY_TOPIC}")
    _produce_sequential_backlog(RECOVERY_TOPIC, n_messages, bootstrap)

    # --- phase 1: start consumer, let it consume `kill_after` messages, then SIGKILL it ---
    env = os.environ.copy()
    proc = subprocess.Popen(
        [sys.executable, worker_script, "--topic", RECOVERY_TOPIC, "--group-id", group_id,
         "--bootstrap-server", bootstrap, "--out", consumed_log, "--max-messages", str(kill_after)],
        env=env,
    )
    proc.wait(timeout=120)  # worker exits on its own after consuming kill_after messages, right before checkpoint of interest
    # Simulate a genuine mid-drain crash: restart it and kill -9 shortly after, at a random point.
    proc2 = subprocess.Popen(
        [sys.executable, worker_script, "--topic", RECOVERY_TOPIC, "--group-id", group_id,
         "--bootstrap-server", bootstrap, "--out", consumed_log, "--max-messages", str(n_messages)],
        env=env,
    )
    time.sleep(2)  # let the rebalance complete and it start consuming, but not finish, before the kill
    kill_ts = time.time()
    proc2.send_signal(signal.SIGKILL)
    proc2.wait(timeout=30)

    # --- phase 2: restart, measure time to first-message-after-restart and full drain ---
    restart_launch_ts = time.time()
    proc3 = subprocess.Popen(
        [sys.executable, worker_script, "--topic", RECOVERY_TOPIC, "--group-id", group_id,
         "--bootstrap-server", bootstrap, "--out", consumed_log, "--max-messages", str(n_messages),
         "--report-first-message-ts"],
        env=env, stdout=subprocess.PIPE, text=True,
    )
    first_msg_line = proc3.stdout.readline()
    first_msg_ts = None
    if first_msg_line and first_msg_line.startswith("FIRST_MESSAGE_TS="):
        first_msg_ts = float(first_msg_line.strip().split("=", 1)[1])
    proc3.wait(timeout=120)
    drain_complete_ts = time.time()

    recovery_time_to_first_message_s = (first_msg_ts - restart_launch_ts) if first_msg_ts else None
    recovery_time_to_full_drain_s = drain_complete_ts - restart_launch_ts

    # --- verify no data loss / duplication ---
    seqs = []
    if os.path.exists(consumed_log):
        with open(consumed_log) as f:
            for line in f:
                parts = line.strip().split(",")
                if len(parts) >= 1 and parts[0] != "":
                    seqs.append(int(parts[0]))
    expected = set(range(n_messages))
    got = seqs
    got_set = set(got)
    missing = sorted(expected - got_set)
    duplicates = len(got) - len(got_set)

    result = {
        "n_messages": n_messages,
        "kill_after_approx": kill_after,
        "kill_ts": kill_ts,
        "restart_launch_ts": restart_launch_ts,
        "recovery_time_to_first_message_s": recovery_time_to_first_message_s,
        "recovery_time_to_full_drain_s": recovery_time_to_full_drain_s,
        "total_messages_consumed_across_all_runs": len(got),
        "unique_messages_consumed": len(got_set),
        "missing_count": len(missing),
        "missing_sample": missing[:20],
        "duplicate_count": duplicates,
        "no_data_loss": len(missing) == 0,
        "no_duplication": duplicates == 0,
    }
    try:
        os.remove(consumed_log)
    except OSError:
        pass
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("throughput")
    p1.add_argument("--topic", required=True)
    p1.add_argument("--rate", type=float, default=200.0)
    p1.add_argument("--duration", type=float, default=20.0)
    p1.add_argument("--sources", type=int, default=10)
    p1.add_argument("--consumers", type=int, default=3)

    p2 = sub.add_parser("scalability")
    p2.add_argument("--partitions", default="1,3,6")
    p2.add_argument("--backlog-size", type=int, default=30000, help="informational target; actual sent count is measured, see backlog_produced")

    p3 = sub.add_parser("recovery")
    p3.add_argument("--n-messages", type=int, default=3000)
    p3.add_argument("--kill-after", type=int, default=1200)

    sub.add_parser("all")

    args = ap.parse_args()
    out = {}

    if args.cmd == "throughput":
        out = throughput_latency_test(args.topic, args.rate, args.duration, args.sources, args.consumers)
    elif args.cmd == "scalability":
        parts = [int(x) for x in args.partitions.split(",")]
        out = {"scalability": scalability_drain_sweep(parts, args.backlog_size)}
    elif args.cmd == "recovery":
        out = recovery_test(args.n_messages, args.kill_after)
    elif args.cmd == "all":
        out["throughput_latency"] = {}
        for topic in ["nih_idsr", "pmd_weather", "ndma_sitrep", "hospital_feed"]:
            out["throughput_latency"][topic] = throughput_latency_test(topic, rate=200, duration=15, n_sources=10, n_consumers=3)
        out["scalability"] = scalability_drain_sweep([1, 3, 6], backlog_size=30000)
        out["recovery"] = recovery_test(n_messages=3000, kill_after=1200)

    print(json.dumps(out, indent=2, default=str))
    with open(os.path.join(HERE, "results.json"), "w") as f:
        json.dump(out, f, indent=2, default=str)


if __name__ == "__main__":
    main()
