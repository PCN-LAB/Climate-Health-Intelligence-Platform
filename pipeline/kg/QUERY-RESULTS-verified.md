# Verified SPARQL results + the engine benchmark that settled ADR decision D3b

**Date:** 2026-08-17 · Run by the orchestrator against `out/chip-kg.nt` (the 471,715-triple slice).
Kept separate from `KG-REPORT.md` because that file was being appended to concurrently.

---

## 1. The benchmark: rdflib is not viable for this graph

Measured on the **slice** (471,715 triples — 12× smaller than the full 5.89 M ABox):

| Step | rdflib (in-memory) | Oxigraph |
|---|---:|---:|
| Load slice (471 k triples) | 11.4 s | — |
| Load **full** ABox (5.89 M triples) | **> 900 s, did not complete** | **5.9 s** |
| QUERY_A — one district-week, both domains | 3.54 s | — |
| **QUERY_B — the 3-week lag query** | **576.43 s** | — |
| QUERY_C — zero vs not-reported | 0.22 s | — |
| Equivalent cross-domain join, full graph | — | **0.86 s** |
| DOID-mediated district totals, full graph | — | **0.05 s** |

**576 seconds for a single lag query** is the finding. The lag query is not an exotic case — it is
*the* query this platform exists to answer, and it is the one rdflib handles worst, because the
`chip:precedes` epi-week spine walk plus a two-domain join explodes into nested loops with no index.
This is what stalled the original KG build agent (a 600 s watchdog fired mid-query).

**Consequence:** decision **D3b** — use `pyoxigraph`, load ABox **and** TBox. `run_queries.py` as
originally written uses rdflib and should not be used.

---

## 2. QUERY_A — climate and disease retrieved by ONE query shape

The platform's core structural claim is that climate and health are the same kind of thing: a value
of a property, of a place, at a time. This query asks for *everything observed* in one district in
one epi-week and gets both domains back through identical structure — no join between two schemas:

| domain | observed property | result |
|---|---|---|
| climate | `chip:AirTemperature` | 11.23 |
| climate | `chip:AirTemperatureMax` | 18.4 |
| climate | `chip:AirTemperatureMin` | 6.23 |
| climate | `chip:Precipitation` | 0.0 |
| climate | `chip:RelativeHumidity` | 85.0 |
| disease | `chip:Malaria` | 226.0 |
| disease | `chip:Pneumonia` | 1260.0 |
| disease | `chip:DogBite` | 142.0 |
| disease | `chip:ILI` | 12.0 |
| disease | `chip:CutaneousLeishmaniasis` | 11.0 |
| disease | `chip:HepatitisD` | 6.0 |

This is the SOSA backbone paying off exactly as `CHIP-ONTOLOGY-v2.md` §2.2 predicted.

## 3. QUERY_B — the lag query works, and the results are epidemiologically coherent

Dengue cases in week *W* against precipitation in week *W−3*, same district, traversing the
`chip:precedes` spine:

| District | Week W | Dengue | Week W−3 | Precip mm |
|---|---|---:|---|---:|
| Peshawar | 2025-W44 | 215 | 2025-W41 | 4.1 |
| Peshawar | 2025-W41 | 125 | 2025-W38 | 4.1 |
| Peshawar | 2025-W45 | 125 | 2025-W42 | 0.0 |
| Peshawar | 2025-W38 | 43 | 2025-W35 | 22.6 |
| Rawalpindi | 2021-W27 | 46 | 2021-W24 | 7.9 |
| Attock | 2022-W18 | 36 | 2022-W15 | 3.5 |
| Kasur | 2022-W18 | 26 | 2022-W15 | 0.4 |
| Rawalpindi | 2022-W23 | 21 | 2022-W20 | 0.4 |
| Badin | 2025-W43 | 9 | 2025-W40 | 20.5 |
| Kasur | 2021-W34 | 6 | 2021-W31 | 6.6 |

**Sanity check passes:** Peshawar dominating the dengue series is correct — KP, and Peshawar
specifically, carried Pakistan's largest recent dengue burden. Rawalpindi, Attock, Kasur and Lahore's
neighbours are the other well-documented dengue corridor. The graph is not producing noise.

**Interpretive caution — do not quote these as an effect size.** Two reasons:
1. Per `docs/FINDING-rank-censoring.md`, **91% of dengue district-weeks are rank-censored**, so this
   is a heavily range-truncated sample of the high tail only.
2. The rows show high dengue alongside *low* W−3 precipitation, which does **not** falsify the
   rainfall hypothesis: these are late-season weeks (W38–W45, i.e. Sep–Nov) where dengue peaks
   *after* the monsoon has ended. The biologically meaningful lag from monsoon rainfall to the
   post-monsoon dengue peak is longer than 3 weeks, and the district-level correlation analysis
   (precip lag-2w ρ=+0.208, temp lag-4w ρ=+0.253) is measured across all weeks rather than the top
   20. A proper analysis needs a censoring-aware model over the full series, not the ORDER BY DESC
   head.

## 4. QUERY_C — the tri-state is visible and queryable

For one district-category series, consecutive weeks come back correctly separated: `not_reported`
across 2025-W30…2026-W03 with `n/a`, and a single `reported_or_zero` at 2025-W48 with value `0.0`.
That contrast — a genuine reported zero embedded in a long reporting gap — is precisely the
distinction the legacy `parse_silver.py` destroyed by collapsing both to SQL NULL.
