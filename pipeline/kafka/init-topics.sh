#!/usr/bin/env bash
# Creates the CHIP per-source Kafka topics with explicit, bounded retention.
#
# Per docs/DECISION-ingestion-and-forecast-architecture.md §1.2, one topic per named
# source in ADR-002 (docs/architecture_v1/architecture/adr/002-kafka-spark-scope.md):
#   nih_idsr      - NIH IDSR weekly disease bulletins (~1 doc/week, ~1,300 records)
#   pmd_weather   - climate/weather source, currently Open-Meteo per the project's
#                   superseding decision (not literal PMD) — topic name kept for
#                   consistency with ADR-002's naming (~160 records/day)
#   ndma_sitrep   - NDMA/PDMA situation reports (a few docs/day)
#   hospital_feed - PLACEHOLDER for the anticipated hospital integration. No real
#                   producer exists yet; this topic exists so the ingestion pattern
#                   is proven before a real connection is scoped.
#
# Deliberately NOT created: a "news" topic. geonews.db / the news corpus is ingested
# via the NAaaS API pull (ADR-013), a separate path from Kafka entirely — see
# ADR-002 A1's "no genuinely continuous stream anywhere in CHIP" note. Adding a Kafka
# topic for news would contradict that decision.
#
# Retention is bounded on every topic (disk is the tight constraint on this box):
# 3 days OR 256MB per partition, whichever comes first. At real measured volume
# (~200-1,500 msgs/day total, sub-1KB messages) this is generous; at the synthetic
# benchmark load it caps disk growth deliberately.
#
# Run inside the broker container:
#   sg docker -c "docker compose -f pipeline/kafka/docker-compose.yml exec kafka bash /scripts/init-topics.sh"
# Partition count is overridable for the scalability benchmark:
#   sg docker -c "docker compose -f pipeline/kafka/docker-compose.yml exec kafka bash /scripts/init-topics.sh 6"

set -euo pipefail

PARTITIONS="${1:-3}"
BOOTSTRAP="localhost:9092"
RETENTION_MS=$((3 * 24 * 60 * 60 * 1000))   # 3 days
RETENTION_BYTES=$((256 * 1024 * 1024))       # 256MB per partition
KAFKA_TOPICS=/opt/kafka/bin/kafka-topics.sh

TOPICS=(nih_idsr pmd_weather ndma_sitrep hospital_feed)

for t in "${TOPICS[@]}"; do
  echo "=== creating/altering topic: $t (partitions=$PARTITIONS) ==="
  "$KAFKA_TOPICS" --bootstrap-server "$BOOTSTRAP" \
    --create --if-not-exists \
    --topic "$t" \
    --partitions "$PARTITIONS" \
    --replication-factor 1 \
    --config "retention.ms=${RETENTION_MS}" \
    --config "retention.bytes=${RETENTION_BYTES}" \
    --config "segment.bytes=$((64 * 1024 * 1024))" \
    --config "cleanup.policy=delete"

  # If the topic already existed with a different partition count (scalability
  # sweep), bump partitions up (Kafka cannot reduce partition count on a live topic).
  "$KAFKA_TOPICS" --bootstrap-server "$BOOTSTRAP" \
    --alter --topic "$t" --partitions "$PARTITIONS" || true
done

echo "=== topic list ==="
"$KAFKA_TOPICS" --bootstrap-server "$BOOTSTRAP" --describe
