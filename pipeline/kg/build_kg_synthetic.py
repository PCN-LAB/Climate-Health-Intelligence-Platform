#!/usr/bin/env python3
"""
CHIP Knowledge Graph builder -- SYNTHETIC-DATA VARIANT.

This is a parameter-only fork of pipeline/kg/build_kg.py (the real-data
builder, left completely untouched) pointed at the synthetic gold panels in
pipeline/gold_synthetic/ instead of pipeline/gold/, writing to
pipeline/kg/out_synthetic/ instead of pipeline/kg/out/. Every other line of
graph-building logic is identical to build_kg.py on purpose -- the whole
point of the demo toggle is that the synthetic KG has the exact same shape
as the real one, just complete.

Two differences from build_kg.py, both isolated to load_reference() /
build_district_lookup() and SOURCE2SYSTEM, both commented at their call
site below:
  1. district_raw in the synthetic disease/vector panels is the gazetteer's
     `district_en` name (not a raw bulletin string), because
     geo/district_crosswalk.csv only carries strings actually observed in a
     real bulletin and is missing 15 of the 164 gazetteer pcodes (mostly
     Gilgit-Baltistan districts that never appeared in a real table) --
     see pipeline/gold_synthetic/README.md. A direct pcode<->district_en
     lookup is added on top of (not instead of) the real crosswalk lookup,
     so all 164 synthetic districts resolve.
  2. SOURCE2SYSTEM gets one additional entry, "synthetic" ->
     "SyntheticGenerator", so synthetic DiseaseObs/VectorObs rows carry a
     sosa:madeBySensor triple too (chip:SyntheticGenerator is not minted in
     the TBox -- this is a plain ABox IRI, which SPARQL/RDF does not
     require to be pre-declared; harmless and consistent with how
     chip:sourceFile / chip:tableNo are already emitted without a TBox
     declaration).

Original build_kg.py docstring, otherwise unchanged, follows:

Reads the verified gold panels (pipeline/gold/*.parquet), the gazetteer +
crosswalk (geo/*.csv), and the surveillance category map
(ontology/surveillance_category_map.csv), and instantiates an ABox against
the chip-ontology-v2 TBox (+ pipeline/kg/tbox_extension.ttl, an additive
extension for chip:ReportingGap and chip:RankCensoredObservation).

Two outputs, both real and both measured (never asserted):
  1. FULL-SCALE dump: pipeline/kg/out_synthetic/chip-kg-full.nt (N-Triples,
     streamed directly to disk -- not held in an rdflib Graph, because the
     full ABox runs into the multi-million-triple range and an in-memory
     rdflib store is not worth the RAM at that scale).
  2. SLICE: pipeline/kg/out_synthetic/chip-kg.ttl -- TBox + a bounded,
     defensible subset of the ABox (12 districts spanning all 7
     provinces/territories, chosen to include Punjab districts with
     PITB-DSS vector coverage, PLUS every province-level row, PLUS the full
     EpiWeek spine) actually loaded into rdflib, actually parsed back,
     actually queried by pipeline/kg/queries.sparql.

Four missing-data states are kept structurally distinct (never coalesced);
in the synthetic panels only the first ever fires, by construction:
  reported/zero   -> chip:DiseaseObs / chip:ClimateObs / chip:VectorObs, sosa:hasResult = value
  not_reported    -> chip:ReportingGap (no result, ever)
  rank-censored   -> chip:RankCensoredObservation (NIH district top-N tables only;
                      see docs/FINDING-rank-censoring.md), chip:upperBound, chip:censoringRank
  unparsed        -> chip:ReportingGap with gapReason='unparsed' (161 disease-panel rows)

Run:
    source .venv/bin/activate
    python3 pipeline/kg/build_kg_synthetic.py
"""
import csv
import datetime
import re
import sys
import time
from pathlib import Path

import pandas as pd
import rdflib

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "pipeline" / "gold_synthetic"
GEO = ROOT / "geo"
ONT = ROOT / "ontology"
KG = ROOT / "pipeline" / "kg"
OUT = KG / "out_synthetic"
OUT.mkdir(parents=True, exist_ok=True)

CHIP = "https://chip.pcn.nu.edu.pk/ns/"
XSD = "http://www.w3.org/2001/XMLSchema#"
SOSA = "http://www.w3.org/ns/sosa/"
TIME = "http://www.w3.org/2006/time#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
GEOV = "http://www.w3.org/2003/01/geo/wgs84_pos#"

# ---------------------------------------------------------------------------
# N-Triples writer helpers (no rdflib term objects -- raw string assembly,
# fast enough for millions of lines; rdflib is used only to load+verify the
# TBox and the (much smaller) slice graph).
# ---------------------------------------------------------------------------

def esc(s: str) -> str:
    return (str(s).replace("\\", "\\\\").replace('"', '\\"')
            .replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))


def iri(local: str) -> str:
    return f"<{CHIP}{local}>"


def full_iri(u: str) -> str:
    return f"<{u}>"


def lit(s) -> str:
    return f'"{esc(s)}"'


def lit_lang(s, lang="en") -> str:
    return f'"{esc(s)}"@{lang}'


def lit_typed(v, dtype) -> str:
    return f'"{esc(v)}"^^<{dtype}>'


def lit_int(v) -> str:
    return lit_typed(int(v), XSD + "integer")


def lit_double(v) -> str:
    return lit_typed(repr(float(v)), XSD + "double")


def lit_date(d: str) -> str:
    return lit_typed(d, XSD + "date")


RDF_TYPE = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>"


def trip(s, p, o) -> str:
    return f"{s} {p} {o} .\n"


# ---------------------------------------------------------------------------
# Category-label normalization (whitespace/punctuation-insensitive), per
# orchestrator finding docs/FINDING-rank-censoring.md ("Aside" section).
# ---------------------------------------------------------------------------

# Delegate to the single canonical normalizer in ontology/normalize_category.py.
# The previous local implementation lacked NFKC folding and did not strip Unicode
# control characters -- 56 labels / 9,467 panel rows carry a literal U+0002 leaked by
# PDF extraction (e.g. 'OPD\x02 Susp pertussis'), which silently failed every join and
# looked like unknown vocabulary. Keeping two definitions of "the same" normalization
# is how those two behaviours drift apart, so there is now exactly one.
sys.path.insert(0, str(ROOT / "ontology"))
from normalize_category import normalize as _normalize_category  # noqa: E402


def norm_cat(s):
    return _normalize_category(s)


# canonical_category (surveillance_category_map.csv) -> chip: local individual name
# (these are the 39 chip:DiseaseCategory/SyndromicCategory/ExposureCategory
# individuals already minted in ontology/chip-ontology-v2.ttl -- reused, not
# re-minted).
CANON2LOCAL = {
    "AD (Non-Cholera)": "AD_NonCholera",
    "AFP (Acute Flaccid Paralysis)": "AFP",
    "ALRI < 5 years": "ALRI_Under5",
    "AWD (Acute Watery Diarrhoea / Suspected Cholera)": "AWD",
    "Acute Viral Hepatitis A/E (composite)": "AcuteViralHepatitisAE",
    "Anthrax": "Anthrax",
    "Brucellosis": "Brucellosis",
    "CCHF": "CCHF",
    "COVID-19": "COVID19",
    "Chikungunya": "Chikungunya",
    "Cutaneous Leishmaniasis": "CutaneousLeishmaniasis",
    "Dengue": "Dengue",
    "Diphtheria": "Diphtheria",
    "Dog Bite": "DogBite",
    "Hepatitis A": "HepatitisA",
    "Hepatitis B": "HepatitisB",
    "Hepatitis C": "HepatitisC",
    "Hepatitis D": "HepatitisD",
    "Hepatitis E": "HepatitisE",
    "ILI (Influenza-Like Illness)": "ILI",
    "Influenza": "Influenza",
    "Malaria": "Malaria",
    "Measles": "Measles",
    "Meningitis": "Meningitis",
    "Mpox": "Mpox",
    "Mumps": "Mumps",
    "Naegleria Meningitis (PAM)": "NaegleriaMeningitis",
    "Neonatal Tetanus": "NeonatalTetanus",
    "Nipah": "Nipah",
    "Pertussis": "Pertussis",
    "Pneumonia": "Pneumonia",
    "Poliomyelitis": "Poliomyelitis",
    "Rabies": "Rabies",
    "SARI (Severe Acute Respiratory Infection/Illness)": "SARI",
    "Snake Bite": "SnakeBite",
    "Tuberculosis": "Tuberculosis",
    "Typhoid": "Typhoid",
    "Viral Hepatitis B/C/D (composite)": "ViralHepatitisBCD",
    "Zika": "Zika",
}

SOURCE2SYSTEM = {
    "NIH": "NIH_IDSR",
    "DHIS": "DHIS2",
    "PITB-DSS": "PITB_DSS",
    "AJK": "AJK_IDSR",
    "Punjab Health Week": "PunjabHealthWeek",
    "WHO": "WHO_DEWS",
    "synthetic": "SyntheticGenerator",
}

PROVINCE_RAW2PCODE = {
    "ajk": "PK1", "azad kashmir": "PK1", "azad jamu and kashmir": "PK1",
    "azad jammu and kashmir": "PK1",
    "balochistan": "PK2", "baloch.": "PK2",
    "gb": "PK3", "gilgit baltistan": "PK3", "gilgit-baltistan": "PK3",
    "ict": "PK4", "islamabad": "PK4",
    "kp": "PK5", "khyber pakhtun khwa": "PK5", "khyber pakhtunkhwa": "PK5", "kpk": "PK5",
    "punjab": "PK6", "punjab*": "PK6",
    "sindh": "PK7",
}

# Slice districts: 12 pcodes spanning all 7 provinces/territories, including
# several Punjab districts with PITB-DSS vector coverage (needed for query f)
# and full multi-year history (needed for query b's lag join against climate,
# which only starts 2020-W53, and query f's vector data, which only runs
# 2015-2018 -- picking districts rather than a year-window is what lets one
# slice serve both).
SLICE_PCODES = {
    "PK617",  # Lahore, Punjab
    "PK630",  # Rawalpindi, Punjab
    "PK608",  # Faisalabad, Punjab
    "PK622",  # Multan, Punjab
    "PK601",  # Attock, Punjab (vector)
    "PK614",  # Kasur, Punjab (vector)
    "PK701",  # Badin, Sindh
    "PK528",  # Peshawar, KP
    "PK226",  # Quetta, Balochistan
    "PK107",  # Muzaffarabad, AJK
    "PK305",  # Gilgit, GB
    "PK401",  # Islamabad, ICT
}


def load_reference():
    gaz = pd.read_csv(GEO / "district_gazetteer.csv")
    cw = pd.read_csv(GEO / "district_crosswalk.csv")
    catmap = pd.read_csv(ONT / "surveillance_category_map.csv")
    return gaz, cw, catmap


def build_district_lookup(cw, gaz=None):
    """raw district string -> pcode, only for match_method != unmatched.

    SYNTHETIC VARIANT: additionally overlays a direct district_en -> pcode
    identity mapping from the gazetteer for every one of the 164 districts,
    since the synthetic panels use district_en verbatim as district_raw and
    district_crosswalk.csv (raw strings actually observed in a real
    bulletin) is missing 15 of the 164 pcodes. The crosswalk-derived
    entries are added first, gazetteer identity entries second, so a
    genuine crosswalk collision (none expected -- district_en strings are
    unique) would still prefer the crosswalk's own vetted mapping.
    """
    lut = {}
    for _, r in cw.iterrows():
        if r["match_method"] != "unmatched" and pd.notna(r["matched_pcode"]):
            lut[r["raw_string"]] = r["matched_pcode"]
    if gaz is not None:
        added = 0
        for _, r in gaz.iterrows():
            if r["district_en"] not in lut:
                lut[r["district_en"]] = r["pcode"]
                added += 1
        print(f"  (synthetic) added {added} gazetteer district_en->pcode identity "
              f"entries not already covered by the crosswalk")
    return lut


def build_category_lookup(catmap):
    """normalized reported_label -> canonical_category (first-wins on collision)."""
    lut = {}
    collisions = []
    for _, r in catmap.iterrows():
        k = norm_cat(r["reported_label"])
        if k in lut and lut[k] != r["canonical_category"]:
            collisions.append((k, lut[k], r["canonical_category"]))
            continue
        lut.setdefault(k, r["canonical_category"])
    return lut, collisions


def get_nih_vocabulary(tbox_graph):
    """chip: local names of every SurveillanceCategory with chip:reportedBy chip:NIH_IDSR."""
    CHIPNS = rdflib.Namespace(CHIP)
    vocab = set()
    for s in tbox_graph.subjects(CHIPNS.reportedBy, CHIPNS.NIH_IDSR):
        vocab.add(str(s).split("/")[-1])
    return vocab


def iso_week_start(epiweek_id: str) -> str:
    y, w = epiweek_id.split("-W")
    d = datetime.date.fromisocalendar(int(y), int(w), 1)
    return d.isoformat()


def iso_week_end(epiweek_id: str) -> str:
    y, w = epiweek_id.split("-W")
    d = datetime.date.fromisocalendar(int(y), int(w), 7)
    return d.isoformat()


def main():
    t0 = time.time()
    print("=== CHIP KG build starting ===")

    gaz, cw, catmap = load_reference()
    district_lut = build_district_lookup(cw, gaz)
    category_lut, cat_collisions = build_category_lookup(catmap)
    print(f"district lookup: {len(district_lut)} raw strings -> pcode")
    print(f"category lookup: {len(category_lut)} normalized surface forms -> canonical "
          f"({len(cat_collisions)} collisions dropped: {cat_collisions})")

    tbox = rdflib.Graph()
    tbox.parse(ONT / "chip-ontology-v2.ttl", format="turtle")
    tbox.parse(KG / "tbox_extension.ttl", format="turtle")
    print(f"TBox (v2 + extension) parses clean: {len(tbox)} triples")
    nih_vocab = get_nih_vocabulary(tbox)
    print(f"NIH surveillance vocabulary (chip:reportedBy chip:NIH_IDSR): {len(nih_vocab)} categories")

    df = pd.read_parquet(GOLD / "gold_disease_panel_synthetic_typed.parquet")
    vdf = pd.read_parquet(GOLD / "gold_vector_panel_synthetic.parquet")
    cdf = pd.read_parquet(GOLD / "gold_climate_panel_synthetic.parquet")
    import os
    _dbg = os.environ.get("KG_DEBUG_LIMIT")
    if _dbg:
        n = int(_dbg)
        df = df.head(n).copy()
        vdf = vdf.head(n).copy()
        cdf = cdf.head(n).copy()
        print(f"*** KG_DEBUG_LIMIT={n} active: truncated inputs for a smoke test ***")
    print(f"loaded: disease={len(df)} vector={len(vdf)} climate={len(cdf)}")

    # -----------------------------------------------------------------
    # EpiWeek spine (full, across all 3 panels) -- chronological order
    # via datetime.date.fromisocalendar, NOT string sort.
    # -----------------------------------------------------------------
    all_weeks = set(df["epiweek_id"].dropna()) | set(vdf["epiweek_id"].dropna()) | set(cdf["epiweek_id"].dropna())
    week_info = []
    for w in all_weeks:
        week_info.append((w, iso_week_start(w)))
    week_info.sort(key=lambda t: t[1])
    print(f"EpiWeek spine: {len(week_info)} distinct epi-weeks, "
          f"{week_info[0][0]} ({week_info[0][1]}) .. {week_info[-1][0]} ({week_info[-1][1]})")

    full_path = OUT / "chip-kg-full.nt"
    slice_path = OUT / "chip-kg-abox-slice.nt"
    full_fh = open(full_path, "w")
    slice_fh = open(slice_path, "w")

    def emit(s, p, o, slice_too):
        line = trip(s, p, o)
        full_fh.write(line)
        if slice_too:
            slice_fh.write(line)

    stats = {
        "location_district": 0, "location_province": 0,
        "epiweek": 0, "precedes": 0,
        "disease_obs": 0, "disease_gap": 0, "disease_gap_unparsed": 0,
        "rank_censored": 0,
        "climate_obs": 0, "vector_obs": 0, "vector_gap": 0,
    }

    # -----------------------------------------------------------------
    # Locations: 160 district pcodes + 7 province pcodes.
    # -----------------------------------------------------------------
    for _, r in gaz.iterrows():
        s = iri(f"Location/{r['pcode']}")
        emit(s, RDF_TYPE, iri("Location"), True)
        emit(s, f"<{CHIP}adminLevel>", lit("district"), True)
        emit(s, f"<{SKOS}prefLabel>", lit_lang(r["district_en"]), True)
        emit(s, f"<{CHIP}boundaryVintage>", lit(r["boundary_vintage"]), True)
        if pd.notna(r["centroid_lat"]):
            emit(s, f"<{GEOV}lat>", lit_typed(r["centroid_lat"], XSD + "decimal"), True)
        if pd.notna(r["centroid_lon"]):
            emit(s, f"<{GEOV}long>", lit_typed(r["centroid_lon"], XSD + "decimal"), True)
        if pd.notna(r["area_sqkm"]):
            emit(s, f"<{CHIP}areaSqkm>", lit_typed(r["area_sqkm"], XSD + "decimal"), True)
        emit(s, f"<{CHIP}province>", lit(r["province_en"]), True)
        if isinstance(r.get("alt_names"), str) and r["alt_names"]:
            for alt in r["alt_names"].split("|"):
                alt = alt.strip()
                if alt:
                    emit(s, f"<{SKOS}altLabel>", lit_lang(alt), True)
        stats["location_district"] += 1

    province_rows = gaz[["province_en", "province_pcode"]].drop_duplicates()
    for _, r in province_rows.iterrows():
        s = iri(f"Location/{r['province_pcode']}")
        emit(s, RDF_TYPE, iri("Location"), True)
        emit(s, f"<{CHIP}adminLevel>", lit("province"), True)
        emit(s, f"<{SKOS}prefLabel>", lit_lang(r["province_en"]), True)
        stats["location_province"] += 1

    # -----------------------------------------------------------------
    # EpiWeek spine + chip:precedes chain + time:Instant begin/end.
    # -----------------------------------------------------------------
    for i, (wid, start) in enumerate(week_info):
        s = iri(f"EpiWeek/{wid}")
        emit(s, RDF_TYPE, iri("EpiWeek"), True)
        emit(s, f"<{SKOS}prefLabel>", lit(wid), True)
        end = iso_week_end(wid)
        b = iri(f"Instant/{wid}/begin")
        e = iri(f"Instant/{wid}/end")
        emit(b, RDF_TYPE, f"<{TIME}Instant>", True)
        emit(b, f"<{TIME}inXSDDate>", lit_date(start), True)
        emit(e, RDF_TYPE, f"<{TIME}Instant>", True)
        emit(e, f"<{TIME}inXSDDate>", lit_date(end), True)
        emit(s, f"<{TIME}hasBeginning>", b, True)
        emit(s, f"<{TIME}hasEnd>", e, True)
        stats["epiweek"] += 1
        if i > 0:
            prev = iri(f"EpiWeek/{week_info[i-1][0]}")
            emit(prev, f"<{CHIP}precedes>", s, True)
            stats["precedes"] += 1

    print(f"Locations + EpiWeek spine written in {time.time()-t0:.1f}s")

    # -----------------------------------------------------------------
    # Disease panel: 4-state handling.
    # -----------------------------------------------------------------
    unjoined_rows = []  # (panel, reason, key, count) aggregated at the end
    unjoined_district = {}
    unjoined_category = {}
    unjoined_epiweek = 0
    unjoined_admin_skip = {"aggregate": 0}
    excluded_pneumonia_sari = 0

    disease_obs_count = 0
    disease_gap_count = 0
    disease_gap_unparsed_count = 0

    # Precompute per-(source_file,table_no) NIH district-table category sets
    # for rank-censoring (see docs/FINDING-rank-censoring.md).
    nih_dist = df[(df["source"] == "NIH") & (df["admin_level"] == "district")].copy()
    nih_dist["norm_cat"] = nih_dist["category_raw"].map(norm_cat)
    nih_dist["canon"] = nih_dist["norm_cat"].map(category_lut)
    nih_dist["local"] = nih_dist["canon"].map(CANON2LOCAL)
    nih_dist["pcode"] = nih_dist["district_raw"].map(district_lut)

    table_groups = nih_dist.groupby(["source_file", "table_no"], sort=False)
    table_ranked = {}       # (file,tno) -> frozenset(local canonical categories ranked)
    table_district_min = {}  # (file,tno,pcode) -> min numeric value among reported/zero rows
    for key, g in table_groups:
        ranked = frozenset(x for x in g["local"].dropna().unique())
        table_ranked[key] = ranked
        num = g[g["value_status"].isin(["reported", "zero"])]
        if len(num):
            mins = num.groupby("pcode")["value"].min()
            for pcode, mv in mins.items():
                if pd.notna(pcode):
                    table_district_min[(key[0], key[1], pcode)] = mv
    print(f"NIH district tables for rank-censoring: {len(table_ranked)}")

    for row in df.itertuples(index=True):
        idx = row.Index
        admin_level = row.admin_level
        district_raw = row.district_raw
        category_raw = row.category_raw
        value_status = row.value_status
        value = row.value
        epiweek_id = row.epiweek_id
        source = row.source
        source_file = row.source_file
        table_no = row.table_no
        pub_date = row.publication_date

        if admin_level == "aggregate":
            unjoined_admin_skip["aggregate"] += 1
            continue

        # --- resolve location ---
        if admin_level == "district":
            pcode = district_lut.get(district_raw)
            if pcode is None:
                unjoined_district[district_raw] = unjoined_district.get(district_raw, 0) + 1
                continue
        elif admin_level == "province":
            pcode = PROVINCE_RAW2PCODE.get(norm_cat(district_raw))
            if pcode is None:
                unjoined_district[f"[province]{district_raw}"] = unjoined_district.get(f"[province]{district_raw}", 0) + 1
                continue
        else:
            continue

        # --- resolve epiweek ---
        if pd.isna(epiweek_id) or not epiweek_id:
            unjoined_epiweek += 1
            continue
        ew_iri = iri(f"EpiWeek/{epiweek_id}")

        # --- resolve category ---
        nc = norm_cat(category_raw)
        canon = category_lut.get(nc)
        if canon is None:
            unjoined_category[category_raw] = unjoined_category.get(category_raw, 0) + 1
            continue
        local = CANON2LOCAL.get(canon)
        if local is None:
            # Pneumonia (SARI) ambiguous label dropped from lookup already;
            # any other unmapped canonical name would land here.
            excluded_pneumonia_sari += 1
            continue
        cat_iri = iri(local)
        loc_iri = iri(f"Location/{pcode}")
        sys_local = SOURCE2SYSTEM.get(source)
        sys_iri = iri(sys_local) if sys_local else None
        in_slice = pcode in SLICE_PCODES or admin_level == "province"

        if value_status in ("reported", "zero"):
            s = iri(f"obs/disease/{idx}")
            emit(s, RDF_TYPE, iri("DiseaseObs"), in_slice)
            emit(s, f"<{SOSA}hasFeatureOfInterest>", loc_iri, in_slice)
            emit(s, f"<{SOSA}observedProperty>", cat_iri, in_slice)
            emit(s, f"<{SOSA}phenomenonTime>", ew_iri, in_slice)
            emit(s, f"<{SOSA}hasResult>", lit_double(value), in_slice)
            if sys_iri:
                emit(s, f"<{SOSA}madeBySensor>", sys_iri, in_slice)
            if isinstance(pub_date, str) and pub_date:
                emit(s, f"<{SOSA}resultTime>", lit_date(pub_date), in_slice)
            emit(s, f"<{CHIP}sourceFile>", lit(source_file), in_slice)
            emit(s, f"<{CHIP}tableNo>", lit_int(table_no), in_slice)
            emit(s, f"<{CHIP}sourceRow>", lit(f"{district_raw} | {category_raw}"), in_slice)
            disease_obs_count += 1
        elif value_status == "not_reported":
            s = iri(f"gap/disease/{idx}")
            emit(s, RDF_TYPE, iri("ReportingGap"), in_slice)
            emit(s, f"<{CHIP}gapLocation>", loc_iri, in_slice)
            emit(s, f"<{CHIP}gapEpiWeek>", ew_iri, in_slice)
            emit(s, f"<{CHIP}gapCategory>", cat_iri, in_slice)
            emit(s, f"<{CHIP}gapReason>", lit("not_reported"), in_slice)
            if sys_iri:
                emit(s, f"<{CHIP}gapSourceSystem>", sys_iri, in_slice)
            emit(s, f"<{CHIP}sourceFile>", lit(source_file), in_slice)
            emit(s, f"<{CHIP}tableNo>", lit_int(table_no), in_slice)
            disease_gap_count += 1
        elif value_status == "unparsed":
            s = iri(f"gap/disease/{idx}")
            emit(s, RDF_TYPE, iri("ReportingGap"), in_slice)
            emit(s, f"<{CHIP}gapLocation>", loc_iri, in_slice)
            emit(s, f"<{CHIP}gapEpiWeek>", ew_iri, in_slice)
            emit(s, f"<{CHIP}gapCategory>", cat_iri, in_slice)
            emit(s, f"<{CHIP}gapReason>", lit("unparsed"), in_slice)
            emit(s, f"<{CHIP}sourceFile>", lit(source_file), in_slice)
            emit(s, f"<{CHIP}tableNo>", lit_int(table_no), in_slice)
            disease_gap_unparsed_count += 1

    stats["disease_obs"] = disease_obs_count
    stats["disease_gap"] = disease_gap_count
    stats["disease_gap_unparsed"] = disease_gap_unparsed_count
    print(f"Disease panel processed in {time.time()-t0:.1f}s: "
          f"obs={disease_obs_count} gap(NR)={disease_gap_count} gap(unparsed)={disease_gap_unparsed_count}")

    # -----------------------------------------------------------------
    # Rank-censored observations (NIH district tables only).
    # -----------------------------------------------------------------
    rc_counter = 0
    for (sfile, tno), ranked in table_ranked.items():
        censored = nih_vocab - ranked
        if not censored:
            continue
        n_rank = len(ranked)
        # districts present in this table
        dpcodes = nih_dist[(nih_dist.source_file == sfile) & (nih_dist.table_no == tno)]["pcode"].dropna().unique()
        # epiweek for this table (should be single-valued)
        ew_vals = nih_dist[(nih_dist.source_file == sfile) & (nih_dist.table_no == tno)]["epiweek_id"].dropna().unique()
        if len(ew_vals) == 0:
            continue
        epiweek_id = ew_vals[0]
        ew_iri = iri(f"EpiWeek/{epiweek_id}")
        for pcode in dpcodes:
            ub = table_district_min.get((sfile, tno, pcode))
            if ub is None:
                continue
            loc_iri = iri(f"Location/{pcode}")
            in_slice = pcode in SLICE_PCODES
            for local in censored:
                rc_counter += 1
                s = iri(f"rc/{rc_counter}")
                emit(s, RDF_TYPE, iri("RankCensoredObservation"), in_slice)
                emit(s, f"<{SOSA}hasFeatureOfInterest>", loc_iri, in_slice)
                emit(s, f"<{SOSA}observedProperty>", iri(local), in_slice)
                emit(s, f"<{SOSA}phenomenonTime>", ew_iri, in_slice)
                emit(s, f"<{SOSA}madeBySensor>", iri("NIH_IDSR"), in_slice)
                emit(s, f"<{CHIP}upperBound>", lit_double(ub), in_slice)
                emit(s, f"<{CHIP}censoringRank>", lit_int(n_rank), in_slice)
                emit(s, f"<{CHIP}sourceFile>", lit(sfile), in_slice)
                emit(s, f"<{CHIP}tableNo>", lit_int(tno), in_slice)
    stats["rank_censored"] = rc_counter
    print(f"Rank-censored observations: {rc_counter} in {time.time()-t0:.1f}s")

    # -----------------------------------------------------------------
    # Vector panel.
    # -----------------------------------------------------------------
    vector_obs = 0
    vector_gap = 0
    vunjoined_district = {}
    vunjoined_epiweek = 0
    vunjoined_admin_skip = 0
    for row in vdf.itertuples(index=True):
        idx = row.Index
        if row.admin_level != "district":
            vunjoined_admin_skip += 1
            continue
        pcode = district_lut.get(row.district_raw)
        if pcode is None:
            vunjoined_district[row.district_raw] = vunjoined_district.get(row.district_raw, 0) + 1
            continue
        if pd.isna(row.epiweek_id) or not row.epiweek_id:
            vunjoined_epiweek += 1
            continue
        ew_iri = iri(f"EpiWeek/{row.epiweek_id}")
        loc_iri = iri(f"Location/{pcode}")
        in_slice = pcode in SLICE_PCODES
        measure_slug = re.sub(r"[^A-Za-z0-9]+", "", row.measure_raw)
        if row.value_status in ("reported", "zero"):
            s = iri(f"obs/vector/{idx}")
            emit(s, RDF_TYPE, iri("VectorObs"), in_slice)
            emit(s, f"<{SOSA}hasFeatureOfInterest>", loc_iri, in_slice)
            emit(s, f"<{CHIP}vectorMeasure>", lit(row.measure_raw), in_slice)
            emit(s, f"<{SOSA}phenomenonTime>", ew_iri, in_slice)
            emit(s, f"<{SOSA}hasResult>", lit_double(row.value), in_slice)
            emit(s, f"<{SOSA}madeBySensor>", iri("PITB_DSS"), in_slice)
            emit(s, f"<{CHIP}sourceFile>", lit(row.source_file), in_slice)
            emit(s, f"<{CHIP}tableNo>", lit_int(row.table_no), in_slice)
            vector_obs += 1
        elif row.value_status == "not_reported":
            s = iri(f"gap/vector/{idx}")
            emit(s, RDF_TYPE, iri("ReportingGap"), in_slice)
            emit(s, f"<{CHIP}gapLocation>", loc_iri, in_slice)
            emit(s, f"<{CHIP}gapEpiWeek>", ew_iri, in_slice)
            emit(s, f"<{CHIP}gapReason>", lit("not_reported"), in_slice)
            emit(s, f"<{CHIP}gapSourceSystem>", iri("PITB_DSS"), in_slice)
            vector_gap += 1
    stats["vector_obs"] = vector_obs
    stats["vector_gap"] = vector_gap
    print(f"Vector panel processed in {time.time()-t0:.1f}s: obs={vector_obs} gap={vector_gap}")

    # -----------------------------------------------------------------
    # Climate panel -- already keyed by pcode + epiweek_id, no crosswalk join
    # needed. 5 variables per row emitted as separate ClimateObs individuals
    # (core measured columns; lag/rolling columns are derived/query-time
    # convenience fields and are NOT re-emitted as new observations --
    # documented limitation in KG-REPORT.md).
    # -----------------------------------------------------------------
    CLIMATE_VARS = [
        ("precip_sum_mm", "Precipitation"),
        ("temp_mean", "AirTemperature"),
        ("temp_max_mean", "AirTemperatureMax"),
        ("temp_min_mean", "AirTemperatureMin"),
        ("rh_mean", "RelativeHumidity"),
    ]
    climate_obs = 0
    for row in cdf.itertuples(index=True):
        idx = row.Index
        loc_iri = iri(f"Location/{row.pcode}")
        ew_iri = iri(f"EpiWeek/{row.epiweek_id}")
        in_slice = row.pcode in SLICE_PCODES
        for col, varname in CLIMATE_VARS:
            v = getattr(row, col)
            if v is None or (isinstance(v, float) and pd.isna(v)):
                continue
            s = iri(f"obs/climate/{idx}/{varname}")
            emit(s, RDF_TYPE, iri("ClimateObs"), in_slice)
            emit(s, f"<{SOSA}hasFeatureOfInterest>", loc_iri, in_slice)
            emit(s, f"<{SOSA}observedProperty>", iri(varname), in_slice)
            emit(s, f"<{SOSA}phenomenonTime>", ew_iri, in_slice)
            emit(s, f"<{SOSA}hasResult>", lit_double(v), in_slice)
            emit(s, f"<{SOSA}usedProcedure>", iri("ERA5Reanalysis"), in_slice)
            climate_obs += 1
    stats["climate_obs"] = climate_obs
    print(f"Climate panel processed in {time.time()-t0:.1f}s: obs={climate_obs}")

    full_fh.close()
    slice_fh.close()

    # -----------------------------------------------------------------
    # unjoined_rows.csv -- everything dropped, with counts, never silent.
    # -----------------------------------------------------------------
    with open(OUT / "unjoined_rows.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["panel", "reason", "key", "row_count"])
        for k, v in sorted(unjoined_district.items(), key=lambda x: -x[1]):
            w.writerow(["disease", "district_unmatched", k, v])
        for k, v in sorted(unjoined_category.items(), key=lambda x: -x[1]):
            w.writerow(["disease", "category_unmapped", k, v])
        w.writerow(["disease", "missing_epiweek_id", "", unjoined_epiweek])
        w.writerow(["disease", "admin_level_aggregate_excluded", "", unjoined_admin_skip["aggregate"]])
        w.writerow(["disease", "canonical_category_ambiguous_pneumonia_sari", "", excluded_pneumonia_sari])
        for k, v in sorted(vunjoined_district.items(), key=lambda x: -x[1]):
            w.writerow(["vector", "district_unmatched", k, v])
        w.writerow(["vector", "missing_epiweek_id", "", vunjoined_epiweek])
        w.writerow(["vector", "admin_level_not_district_excluded", "", vunjoined_admin_skip])

    total_unjoined_district_rows = sum(unjoined_district.values())
    total_unjoined_category_rows = sum(unjoined_category.values())
    total_vunjoined_district_rows = sum(vunjoined_district.values())

    print(f"\nunjoined_rows.csv written: "
          f"district-join failures={total_unjoined_district_rows} rows, "
          f"category-join failures={total_unjoined_category_rows} rows, "
          f"missing-epiweek={unjoined_epiweek} rows, "
          f"aggregate-excluded={unjoined_admin_skip['aggregate']} rows")

    # -----------------------------------------------------------------
    # Assemble + verify the slice graph (TBox + slice ABox) with rdflib.
    # -----------------------------------------------------------------
    print("\nAssembling slice graph with rdflib for verification + SPARQL testing...")
    slice_graph = rdflib.Graph()
    slice_graph.parse(ONT / "chip-ontology-v2.ttl", format="turtle")
    slice_graph.parse(KG / "tbox_extension.ttl", format="turtle")
    slice_graph.parse(slice_path, format="nt")
    print(f"slice graph parses clean: {len(slice_graph)} triples")
    slice_graph.serialize(destination=str(OUT / "chip-kg.ttl"), format="turtle")
    slice_graph.serialize(destination=str(OUT / "chip-kg.nt"), format="nt")
    print(f"wrote {OUT/'chip-kg.ttl'} and {OUT/'chip-kg.nt'}")

    # Copy TBox-only file for convenience.
    tbox_out = OUT / "chip-tbox.ttl"
    combined_tbox = rdflib.Graph()
    combined_tbox.parse(ONT / "chip-ontology-v2.ttl", format="turtle")
    combined_tbox.parse(KG / "tbox_extension.ttl", format="turtle")
    combined_tbox.serialize(destination=str(tbox_out), format="turtle")
    print(f"wrote {tbox_out} ({len(combined_tbox)} triples)")

    # Count full dump lines (= triple count) via wc -l equivalent.
    with open(full_path, "rb") as fh:
        full_lines = sum(1 for _ in fh)
    print(f"\nFull dump {full_path}: {full_lines} lines (triples), "
          f"{full_path.stat().st_size / 1e6:.1f} MB")

    elapsed = time.time() - t0
    print(f"\n=== Build complete in {elapsed:.1f}s ===")

    # Dump a small machine-readable stats file the report generator reads.
    import json
    report_stats = dict(stats)
    report_stats.update({
        "full_dump_triples": full_lines,
        "slice_graph_triples": len(slice_graph),
        "tbox_triples": len(combined_tbox),
        "unjoined_district_rows": total_unjoined_district_rows,
        "unjoined_district_distinct": len(unjoined_district),
        "unjoined_category_rows": total_unjoined_category_rows,
        "unjoined_category_distinct": len(unjoined_category),
        "unjoined_epiweek_rows": unjoined_epiweek,
        "aggregate_excluded_rows": unjoined_admin_skip["aggregate"],
        "vunjoined_district_rows": total_vunjoined_district_rows,
        "vunjoined_epiweek_rows": vunjoined_epiweek,
        "vunjoined_admin_skip_rows": vunjoined_admin_skip,
        "nih_district_tables_for_censoring": len(table_ranked),
        "nih_vocab_size": len(nih_vocab),
    })
    with open(OUT / "build_stats.json", "w") as fh:
        json.dump(report_stats, fh, indent=2)
    print(f"stats written to {OUT/'build_stats.json'}")


if __name__ == "__main__":
    main()
