"""Schema governance for CHIP Kafka topics.

Decision (disk-conscious, see schemas/README.md): plain versioned JSON Schema files
checked into ``pipeline/kafka/schemas/``, validated here via ``jsonschema``, instead
of standing up a Confluent Schema Registry container. Every producer/consumer in this
package should import ``validate(topic, payload)`` rather than hand-rolling checks.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft7Validator, ValidationError

SCHEMA_DIR = Path(__file__).parent / "schemas"

TOPICS = ("nih_idsr", "pmd_weather", "ndma_sitrep", "hospital_feed")


@lru_cache(maxsize=None)
def _validator(topic: str) -> Draft7Validator:
    if topic not in TOPICS:
        raise ValueError(f"unknown CHIP Kafka topic: {topic!r} (known: {TOPICS})")
    schema_path = SCHEMA_DIR / f"{topic}.schema.json"
    with schema_path.open() as f:
        schema = json.load(f)
    Draft7Validator.check_schema(schema)
    return Draft7Validator(schema)


def validate(topic: str, payload: dict) -> None:
    """Raise jsonschema.ValidationError if payload does not conform to topic's schema."""
    _validator(topic).validate(payload)


def is_valid(topic: str, payload: dict) -> bool:
    try:
        validate(topic, payload)
        return True
    except ValidationError:
        return False


__all__ = ["validate", "is_valid", "TOPICS", "ValidationError"]
