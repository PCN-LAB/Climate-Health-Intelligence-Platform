"""Manual curation (propose -> second-person approval) of district and category
resolutions. See docs/CURATION-CONTRACT.md. Pure Python + DuckDB SQL; no FastAPI
imports, so pipeline scripts can use `curation.overrides` directly."""
