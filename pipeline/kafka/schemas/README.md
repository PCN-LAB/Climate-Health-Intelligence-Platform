# CHIP Kafka schemas — versioned JSON Schema files, not Confluent Schema Registry

**Decision:** schema governance for these 4 topics is done with plain versioned JSON
Schema files in this directory, validated in producer/consumer code via the
`jsonschema` library (see `pipeline/kafka/schema_validation.py`), NOT a Confluent
Schema Registry container.

**Why (disk-conscious call, per the environment constraint of ~40GB free):**

- A Confluent Schema Registry container is itself another JVM image (typically
  400-600MB+ on top of the ~600MB `apache/kafka` image already pulled), plus it
  conventionally wants Avro/Protobuf serialization, which pulls in `confluent-kafka`
  (a C extension wrapping librdkafka) or `fastavro` — more image/dependency weight
  for a benchmark harness whose real message volume is ~200-1,500/day.
- At CHIP's actual scale (single-broker, 4 topics, a handful of producer/consumer
  scripts, one team), the thing Schema Registry actually buys — centralized
  compatibility checking across many independent teams/services publishing to the
  same topic — is not the failure mode CHIP has. The failure mode CHIP has (per
  ADR-002 A1) is operational entropy from a small team maintaining too many moving
  parts. A registry service that must itself be kept running, backed up, and
  reasoned about is exactly that kind of added part.
- A versioned `.schema.json` file per topic, checked into git, gives real
  governance: every message includes a `schema_version` field, every
  producer/consumer imports the same validator, and a schema change is a normal
  code-reviewed diff — no separate service, no extra container, no extra RAM/disk.
- This is a deliberate, reversible choice: if CHIP grows to multiple independent
  teams publishing to shared topics without coordinating on schema changes, revisit
  and stand up a real registry then. Not needed today.

Each file here is `<topic>.schema.json`, JSON Schema draft-07, with a top-level
`"schema_version"` the file's own filename-adjacent version comment tracks (bump the
`title`/`$id` version suffix and add a new file, e.g. `nih_idsr.v2.schema.json`, for a
breaking change — keep the old one for backward-compat validation of in-flight
messages during a rollover).
