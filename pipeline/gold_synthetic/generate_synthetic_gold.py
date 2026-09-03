#!/usr/bin/env python3
"""
CHIP synthetic gold-layer generator.

WHAT THIS IS
------------
Produces a schema-identical, COMPLETE drop-in replacement for the three real
gold panels (`pipeline/gold/gold_disease_panel_typed.parquet`,
`gold_climate_panel.parquet`, `gold_vector_panel.parquet`), for a dashboard
demo toggle between "real" (honest, gappy) and "synthetic" (complete,
as-designed) data. Same columns, same dtypes, same district x epiweek keys
downstream code already joins on -- no branching required anywhere else in
the stack.

Real gold files are NEVER read for writing and NEVER modified -- only used
as a read-only reference to learn exact schema/dtypes/value ranges. Outputs
land exclusively under `pipeline/gold_synthetic/`.

REPRODUCIBILITY
---------------
Single seed, set once below: SEED = 20260903 (today's date at authoring
time). Every random draw goes through one `numpy.random.default_rng(SEED)`
instance, consumed in a fixed order (climate -> vector -> disease, and
within disease: district factors -> per-category loop in the fixed sorted
canonical-category order below) so re-running this script byte-for-byte
reproduces the same three parquet files.

GENERATION LOGIC (per output)
------------------------------
1. `gold_climate_panel_synthetic.parquet`
   The real climate panel already has full district x epiweek coverage for
   160/164 districts (2020-W53..2026-W31, ERA5-derived) -- climate is not
   the thing with data-quality gaps in this project (see HANDOFF.md). So:
     - copied forward, not regenerated from scratch;
     - the 4 post-2022-split provisional districts absent from the real
       ERA5 pull (Hub/PK217A, Surab/PK213A, South Waziristan Upper/PK530A,
       South Waziristan Lower/PK530B) are filled by duplicating their
       parent district's row for every week (`parent_pcode` in the
       gazetteer) and relabeling pcode/district_en/province_en -- climate is
       regional/centroid-based, so the parent's series is a reasonable
       stand-in for a same-week split-off district;
     - the only genuine missing-VALUE state in the real file is the
       lag_1w..lag_26w columns' structural NaN in the first few weeks of
       each district's series (insufficient history for a 26-week lookback)
       -- filled per-district via bfill/ffill so no column has a NaN left;
     - core measured columns (precip_sum_mm, temp_*, rh_mean, et0_mean,
       heat_stress_days_ge40c) get a tiny +/-1% multiplicative Gaussian
       perturbation (so "synthetic" isn't a byte-identical copy), then every
       lag_*/roll*_sum column is RECOMPUTED from the perturbed series with
       the identical shift()/rolling(window, min_periods=1) logic used by
       `pipeline/climate/build_climate_panel.py`, so lag columns stay
       internally consistent with the base columns they're derived from.
   No column is added or removed; the climate panel schema has no
   provenance/source field to tag, so none is invented.

2. `gold_vector_panel_synthetic.parquet`
   Real PITB-DSS vector panel is Punjab-only, 36 districts x 2015-W18 to
   2018-W26 (the real program's operational window), 8 underlying measures
   once you canonicalize away ~40 OCR-typo variants of the same 8 labels.
   Synthetic: same 36 Punjab districts x same real epiweek window x the
   8 canonical measure labels, full grid, value_status='reported' always.
   Values are generated as plausible entomological-surveillance magnitudes
   (houses/containers checked >> houses/containers positive, indoor >
   outdoor rarely, mild seasonal bump in monsoon months) with a fixed
   Positive <= Checked constraint enforced per measure pair so the numbers
   are internally sane, not just independently-drawn noise.

3. `gold_disease_panel_synthetic_typed.parquet`
   Full grid: all 164 gazetteer districts x the same disease-panel epiweek
   range as the real file (2015-W03..2026-W20, 592 ISO epiweeks, built with
   `datetime.date.fromisocalendar` exactly like `pipeline/kg/build_kg.py`
   does) x the 53 in-scope canonical categories currently carried by
   `ontology/surveillance_category_map.csv` (category_kind != 'OutOfScope';
   `ontology/category_gap_inventory.csv` was checked too -- its in-scope
   proposed_canonical set is a strict subset of the map's, so it contributes
   no additional categories; see README.md in this directory for the exact
   count reconciliation against the 195-canonical figure in HANDOFF.md,
   which predates the current 578-row map).
   Every row: value_status='reported', is_total=False,
   orientation='district_rows', source='synthetic',
   value_type='count' (verified below: none of the 53 chosen representative
   surface forms classify as rate_pct/ratio under
   `pipeline/gold/add_value_type.py`'s own `classify()`, imported directly
   rather than re-implemented, so real and synthetic use one definition).
   `category_raw` for each canonical category is one exact `reported_label`
   string taken verbatim from `surveillance_category_map.csv` -- guaranteed
   (asserted, not assumed) to resolve through `build_kg.py`'s own
   normalize+lookup path, so every disease row joins into the KG.
   `district_raw` is the gazetteer's `district_en` name -- the synthetic KG
   builder (`pipeline/kg/build_kg_synthetic.py`) is given a direct
   pcode<->district_en lookup for all 164 districts (bypassing
   `district_crosswalk.csv`, which only carries raw strings actually
   observed in real bulletins and is missing 15 of the 164 pcodes,
   mostly Gilgit-Baltistan districts that never appeared in a real table)
   so every synthetic district resolves too.

   Values: baseline per-category median drawn from the real typed panel
   (district-grain, value_status in {reported,zero}, value_type='count'),
   scaled by (a) a district population factor (sqrt-dampened,
   population from the gazetteer, so bigger districts report more), (b) a
   fixed per-district "reporting-completeness" multiplier (lognormal,
   seeded, shared across categories -- some districts just report bigger
   numbers, consistently), and (c) a seasonal multiplier that depends on
   the category's assigned pattern:
     - VECTOR_BORNE (Dengue, Malaria, Chikungunya, Zika, CCHF, Cutaneous
       Leishmaniasis, Visceral Leishmaniasis): driven by a per-province
       monsoon-rainfall proxy calibrated to the *measured* province Jul-Sep
       vs Nov-Feb precipitation means in HANDOFF.md section 2, lagged 4
       weeks (rainfall -> standing water -> Aedes/vector breeding -> case
       reports), per the documented but only partly-observed causal chain
       (finding F-E).
     - WINTER_RESPIRATORY (Influenza, ILI, SARI, Pneumonia, Measles, Mumps,
       Diphtheria, Pertussis, Chickenpox, Rubella, Meningitis): a Dec-Feb
       seasonal bump, amplified in the colder provinces (KP/AJK/GB).
     - COVID-19 (special-cased): near-zero before 2020-W10, a large decaying
       pandemic envelope from 2020 through 2022 modulated by the same
       winter-bump shape, settling to a low endemic floor from 2023 on.
     - everything else: a mild category-specific seasonal wave (phase fixed
       by a hash of the category name, so it's stable across reruns) with
       small amplitude -- most non-vector-borne, non-respiratory diseases in
       the real data show only weak seasonality.
   Counts are drawn from a Negative Binomial (mean = the scaled lambda
   above, fixed overdispersion k=6) rather than Poisson, to match the
   overdispersed look of real surveillance counts rather than
   Poisson-smooth noise.

Run:
    source .venv/bin/activate
    python3 pipeline/gold_synthetic/generate_synthetic_gold.py
"""
from __future__ import annotations

import datetime
import hashlib
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "pipeline" / "gold"
GEO = ROOT / "geo"
ONT = ROOT / "ontology"
OUT = ROOT / "pipeline" / "gold_synthetic"
OUT.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ONT))
from normalize_category import normalize as norm_cat  # noqa: E402

sys.path.insert(0, str(GOLD))
from add_value_type import classify as classify_value_type  # noqa: E402

SEED = 20260903
RNG = np.random.default_rng(SEED)

DISEASE_EPIWEEK_START = (2015, 3)
DISEASE_EPIWEEK_END = (2026, 20)

# Measured province monsoon (Jul-Sep) vs dry-season (Nov-Feb) mean weekly
# precipitation (mm), verbatim from docs/HANDOFF.md section 2 ("Plausibility
# verified"). Islamabad (ICT) is not in that table (too small to break out
# separately in the original ERA5 aggregation write-up) -- approximated as
# Punjab-like, since Islamabad is a Punjab-plain enclave.
PROVINCE_MONSOON_MM = {
    "Sindh": 21.0, "Punjab": 25.3, "Balochistan": 10.4,
    "Khyber Pakhtunkhwa": 29.1, "Azad Kashmir": 34.7,
    "Gilgit Baltistan": 25.3, "Islamabad": 25.3,
}
PROVINCE_DRY_MM = {
    "Sindh": 0.9, "Punjab": 3.9, "Balochistan": 3.2,
    "Khyber Pakhtunkhwa": 13.5, "Azad Kashmir": 18.0,
    "Gilgit Baltistan": 16.6, "Islamabad": 3.9,
}
# Colder provinces get an amplified winter-respiratory bump.
PROVINCE_WINTER_RESP_MULT = {
    "Sindh": 0.7, "Punjab": 1.0, "Balochistan": 0.9,
    "Khyber Pakhtunkhwa": 1.25, "Azad Kashmir": 1.35,
    "Gilgit Baltistan": 1.35, "Islamabad": 1.0,
}

VECTOR_BORNE = {
    "Dengue", "Malaria", "Chikungunya", "Zika", "CCHF",
    "Cutaneous Leishmaniasis", "Visceral Leishmaniasis",
}
WINTER_RESPIRATORY = {
    "Influenza", "ILI (Influenza-Like Illness)",
    "SARI (Severe Acute Respiratory Infection/Illness)", "Pneumonia",
    "Measles", "Mumps", "Diphtheria", "Pertussis", "Chickenpox", "Rubella",
    "Meningitis",
}
COVID_SPECIAL = {"COVID-19"}

# Baseline weekly per-district case-count medians -- anchored to the real
# typed panel's per-canonical-category district-grain median where n>=5
# reported/zero count rows existed (computed once, see README.md), floored
# at a small nonzero value for near-eradicated/import-only diseases so they
# aren't identically zero forever (real surveillance still logs occasional
# suspect cases). Not epidemiologically rigorous by design (task brief) --
# just realistic order-of-magnitude and realistic relative ranking.
BASELINE_MEDIAN = {
    "AD (Non-Cholera)": 90, "AFP (Acute Flaccid Paralysis)": 1,
    "ALRI < 5 years": 40,
    "AWD (Acute Watery Diarrhoea / Suspected Cholera)": 8,
    "Acute Conjunctivitis": 100,
    "Acute Viral Hepatitis A/E (composite)": 3, "Anthrax": 0.4,
    "Brucellosis": 0.5, "CCHF": 1.5, "COVID-19": 2, "Chickenpox": 6,
    "Chikungunya": 0.8, "Cutaneous Leishmaniasis": 5, "Dengue": 15,
    "Diphtheria": 0.5, "Dog Bite": 8, "Gonorrhea": 1, "HIV/AIDS": 1,
    "Hepatitis A": 9, "Hepatitis B": 55, "Hepatitis C": 90,
    "Hepatitis D": 5, "Hepatitis E": 4, "ILI (Influenza-Like Illness)": 80,
    "Influenza": 3, "Leprosy": 0.3, "Malaria": 100, "Measles": 3,
    "Meningitis": 2, "Mpox": 0.3, "Mumps": 1,
    "Naegleria Meningitis (PAM)": 0.2, "Neonatal Tetanus": 0.4,
    "Nipah": 0.15, "Pertussis": 1, "Pneumonia": 65, "Poliomyelitis": 0.2,
    "Pyrexia of Unknown Origin": 1800, "Rabies": 4, "Rubella": 0.5,
    "SARI (Severe Acute Respiratory Infection/Illness)": 5, "Scabies": 1400,
    "Sexually Transmitted Infections": 3, "Snake Bite": 2.5, "Syphilis": 0.4,
    "Trachoma": 10, "Tuberculosis": 17, "Typhoid": 12,
    "Urinary Tract Infection": 800,
    "Viral Hepatitis B/C/D (composite)": 48,
    "Visceral Leishmaniasis": 0.3, "Worm Infestations": 350, "Zika": 0.15,
}

NB_DISPERSION_K = 6.0  # negative-binomial dispersion (lower = more overdispersed)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def iso_epiweeks(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int, str, str]]:
    """[(epi_year, epi_week, epiweek_id, week_start_iso), ...], inclusive."""
    y, w = start
    y1, w1 = end
    out = []
    while True:
        d0 = datetime.date.fromisocalendar(y, w, 1)
        out.append((y, w, f"{y}-W{w:02d}", d0.isoformat()))
        if (y, w) == (y1, w1):
            break
        try:
            datetime.date.fromisocalendar(y, w + 1, 1)
            w += 1
        except ValueError:
            y += 1
            w = 1
        if y > y1 + 1:
            raise RuntimeError("epiweek range walked past end without matching it")
    return out


def load_gazetteer() -> pd.DataFrame:
    gaz = pd.read_csv(GEO / "district_gazetteer.csv")
    med_pop_by_prov = gaz.groupby("province_en")["population"].transform("median")
    gaz["population_filled"] = gaz["population"].fillna(med_pop_by_prov)
    gaz["population_filled"] = gaz["population_filled"].fillna(gaz["population_filled"].median())
    return gaz


def verify_written(path: Path, expect_cols: list[str] | None, expect_dtypes: pd.Series | None,
                    label: str) -> pd.DataFrame:
    assert path.exists(), f"{label}: {path} did not land on disk"
    df = pd.read_parquet(path)
    print(f"  [verify] {label}: {path} -> {len(df):,} rows, {len(df.columns)} cols, "
          f"{path.stat().st_size / 1e6:.1f} MB")
    if expect_cols is not None:
        missing = set(expect_cols) - set(df.columns)
        extra = set(df.columns) - set(expect_cols)
        assert not missing, f"{label}: missing columns vs real schema: {missing}"
        assert not extra, f"{label}: extra columns vs real schema: {extra}"
        assert list(df.columns) == expect_cols, f"{label}: column ORDER differs from real schema"
    return df


# ---------------------------------------------------------------------------
# 1. Climate panel
# ---------------------------------------------------------------------------

def generate_climate(gaz: pd.DataFrame) -> Path:
    print("\n=== [1/3] climate panel ===")
    real_path = GOLD / "gold_climate_panel.parquet"
    real = pd.read_parquet(real_path)
    real_cols = list(real.columns)
    real_dtypes = real.dtypes

    core_cols = ["precip_sum_mm", "precip_days_gt1mm", "temp_max_mean", "temp_min_mean",
                 "temp_mean", "rh_mean", "et0_mean", "heat_stress_days_ge40c"]

    df = real.copy()

    # --- light perturbation of the core measured columns (+/-~1%, floor >=0) ---
    for col in core_cols:
        noise = RNG.normal(1.0, 0.01, size=len(df))
        df[col] = (df[col] * noise).clip(lower=0.0)

    # --- recompute lag_*/roll*_sum from the perturbed core series, per district,
    #     ordered by week_start_date -- identical logic to
    #     pipeline/climate/build_climate_panel.py ---
    df = df.sort_values(["pcode", "week_start_date"]).reset_index(drop=True)
    grouped = df.groupby("pcode", sort=False)
    for lag in range(1, 27):
        df[f"precip_sum_mm_lag_{lag}w"] = grouped["precip_sum_mm"].shift(lag)
        df[f"temp_mean_lag_{lag}w"] = grouped["temp_mean"].shift(lag)
    for w in (4, 8, 12):
        df[f"precip_sum_mm_roll{w}w_sum"] = (
            grouped["precip_sum_mm"].apply(lambda s: s.rolling(window=w, min_periods=1).sum())
            .reset_index(level=0, drop=True)
        )

    # --- fill the structural lead-in NaNs (insufficient lag history at each
    #     district series' start) via bfill then ffill per district, so no
    #     "missing data state" remains anywhere ---
    lag_cols = [c for c in df.columns if "_lag_" in c]
    df[lag_cols] = df.groupby("pcode", sort=False)[lag_cols].transform(lambda g: g.bfill().ffill())
    assert df[lag_cols].isna().sum().sum() == 0, "climate: lag columns still have NaN after fill"

    # --- add the 4 post-2022-split provisional districts absent from the real
    #     ERA5 pull, by duplicating their parent's full time series ---
    have_pcodes = set(df.pcode.unique())
    gaz_pcodes = set(gaz.pcode)
    missing = sorted(gaz_pcodes - have_pcodes)
    added_rows = []
    for pcode in missing:
        row = gaz[gaz.pcode == pcode].iloc[0]
        parent = row["parent_pcode"]
        parent_rows = df[df.pcode == parent].copy()
        if parent_rows.empty:
            print(f"  WARNING: no parent climate rows for {pcode} (parent {parent}); skipping")
            continue
        parent_rows["pcode"] = pcode
        parent_rows["district_en"] = row["district_en"]
        parent_rows["province_en"] = row["province_en"]
        added_rows.append(parent_rows)
        print(f"  {pcode} ({row['district_en']}): {len(parent_rows)} rows copied from parent {parent}")
    if added_rows:
        df = pd.concat([df] + added_rows, ignore_index=True)

    df = df[real_cols]  # exact column set + order
    for col in real_cols:
        if df[col].dtype != real_dtypes[col]:
            df[col] = df[col].astype(real_dtypes[col])

    out_path = OUT / "gold_climate_panel_synthetic.parquet"
    df.to_parquet(out_path, index=False)
    print(f"  wrote {out_path} ({len(df):,} rows, real had {len(real):,})")

    check = verify_written(out_path, real_cols, real_dtypes, "climate")
    assert check.isna().sum().sum() == 0, "climate: NaNs remain somewhere in the synthetic file"
    assert check.pcode.nunique() == 164, f"climate: expected 164 districts, got {check.pcode.nunique()}"
    return out_path


# ---------------------------------------------------------------------------
# 2. Vector panel
# ---------------------------------------------------------------------------

VECTOR_MEASURES = [
    ("Indoor Surveillance Number of Houses Checked", "houses_checked", None),
    ("Indoor Surveillance Number of Houses Positive", "houses_positive", "Indoor Surveillance Number of Houses Checked"),
    ("Indoor Surveillance Total Containers Checked", "containers_checked", None),
    ("Indoor Surveillance Total Containers Positive", "containers_positive", "Indoor Surveillance Total Containers Checked"),
    ("Outdoor Surveillance Number of Spots Checked", "spots_checked", None),
    ("Outdoor Surveillance Number of Spots Positive", "spots_positive", "Outdoor Surveillance Number of Spots Checked"),
    ("Outdoor Surveillance Total Containers Checked", "out_containers_checked", None),
    ("Outdoor Surveillance Total Containers Positive", "out_containers_positive", "Outdoor Surveillance Total Containers Checked"),
]


def generate_vector(gaz: pd.DataFrame) -> Path:
    print("\n=== [2/3] vector panel ===")
    real_path = GOLD / "gold_vector_panel.parquet"
    real = pd.read_parquet(real_path)
    real_cols = list(real.columns)
    real_dtypes = real.dtypes

    weeks = iso_epiweeks((2015, 18), (2018, 26))  # real PITB-DSS operational window
    punjab = gaz[gaz.province_en == "Punjab"].reset_index(drop=True)
    n_d, n_w = len(punjab), len(weeks)
    print(f"  grid: {n_d} Punjab districts x {n_w} weeks x {len(VECTOR_MEASURES)} measures")

    # monsoon bump (Jul-Sep) -- vector surveillance volume rises with mosquito
    # breeding activity in the monsoon window, same rationale as the disease
    # vector-borne categories below.
    week_of_year = np.array([w for (_, w, _, _) in weeks])
    circ = np.minimum(np.abs(week_of_year - 30), 53 - np.abs(week_of_year - 30))
    bump = np.exp(-0.5 * (circ / 6.0) ** 2)  # shape (n_w,)
    seasonal = 0.75 + 0.6 * bump  # 0.75..1.35

    pop = punjab["population_filled"].to_numpy()
    dscale = (pop / np.median(pop)) ** 0.3
    dscale = np.clip(dscale, 0.5, 2.0)
    report_factor = np.clip(RNG.lognormal(0, 0.2, size=n_d), 0.5, 2.0)

    frames = []
    frames_by_key: dict[str, np.ndarray] = {}
    checked_key_of = {
        "houses_positive": "houses_checked",
        "containers_positive": "containers_checked",
        "spots_positive": "spots_checked",
        "out_containers_positive": "out_containers_checked",
    }
    for label, key, _unused in VECTOR_MEASURES:
        base = {
            "houses_checked": 25000, "containers_checked": 90000,
            "spots_checked": 800, "out_containers_checked": 4000,
        }.get(key)
        if base is not None:
            lam = base * dscale[:, None] * report_factor[:, None] * seasonal[None, :]
            p = NB_DISPERSION_K / (NB_DISPERSION_K + lam)
            vals = RNG.negative_binomial(NB_DISPERSION_K, p).astype(float)
        else:
            # positive counts: a small, seasonally-varying fraction of the
            # matching "checked" measure, capped at it.
            checked_vals = frames_by_key[checked_key_of[key]]
            positivity = 0.01 + 0.05 * (seasonal[None, :] - 0.75) / 0.6  # 1%..6%, higher in monsoon
            vals = np.floor(checked_vals * positivity * RNG.uniform(0.6, 1.4, size=checked_vals.shape))
            vals = np.minimum(vals, checked_vals)
        frames_by_key[key] = vals

        d_idx, w_idx = np.meshgrid(np.arange(n_d), np.arange(n_w), indexing="ij")
        rows = pd.DataFrame({
            "admin_level": "district",
            "district_raw": punjab["district_en"].to_numpy()[d_idx.ravel()],
            "province": "Punjab",
            "epi_year": [weeks[j][0] for j in w_idx.ravel()],
            "epi_week": [f"{weeks[j][1]:02d}" for j in w_idx.ravel()],
            "epiweek_id": [weeks[j][2] for j in w_idx.ravel()],
            "measure_raw": label,
            "value": vals.ravel(),
            "value_status": "reported",
            "is_total": False,
            "source": "synthetic",
            "source_file": "synthetic_generator_v1",
            "table_no": 0,
            "table_caption": "Synthetic complete vector panel (see pipeline/gold_synthetic/README.md)",
            "publication_date": [
                (datetime.date.fromisoformat(weeks[j][3]) + datetime.timedelta(days=7)).isoformat()
                for j in w_idx.ravel()
            ],
        })
        frames.append(rows)

    df = pd.concat(frames, ignore_index=True)
    df = df[real_cols]
    for col in real_cols:
        if df[col].dtype != real_dtypes[col]:
            df[col] = df[col].astype(real_dtypes[col])

    out_path = OUT / "gold_vector_panel_synthetic.parquet"
    df.to_parquet(out_path, index=False)
    print(f"  wrote {out_path} ({len(df):,} rows, real had {len(real):,})")

    check = verify_written(out_path, real_cols, real_dtypes, "vector")
    assert (check.value_status == "reported").all()
    assert check.district_raw.nunique() == n_d
    return out_path


# ---------------------------------------------------------------------------
# 3. Disease panel
# ---------------------------------------------------------------------------

def build_category_table() -> pd.DataFrame:
    catmap = pd.read_csv(ONT / "surveillance_category_map.csv")

    # replicate build_kg.py's build_category_lookup exactly, so we can PROVE
    # (not assume) every chosen representative label resolves correctly.
    lut = {}
    for _, r in catmap.iterrows():
        k = norm_cat(r["reported_label"])
        lut.setdefault(k, r["canonical_category"])

    inscope = catmap[catmap.category_kind != "OutOfScope"]
    canon2kind = inscope.drop_duplicates("canonical_category").set_index("canonical_category")["category_kind"].to_dict()

    reps = {}
    for _, r in inscope.iterrows():
        c = r["canonical_category"]
        if c in reps:
            continue
        label = r["reported_label"]
        if lut.get(norm_cat(label)) == c:
            reps[c] = label

    missing = sorted(set(canon2kind) - set(reps))
    assert not missing, f"could not find a self-consistent representative label for: {missing}"

    # category_gap_inventory.csv: verify (not assume) it adds nothing new.
    gap_path = ONT / "category_gap_inventory.csv"
    if gap_path.exists():
        gap = pd.read_csv(gap_path)
        gap_inscope = set(gap[gap.proposed_kind != "OutOfScope"]["proposed_canonical"].unique())
        extra = gap_inscope - set(reps)
        if extra:
            print(f"  NOTE: category_gap_inventory.csv has {len(extra)} in-scope canonical "
                  f"categories not in surveillance_category_map.csv (skipped, no representative "
                  f"surface form available): {sorted(extra)[:10]}")

    rows = []
    for c, label in reps.items():
        vtype = classify_value_type(label)
        rows.append({
            "canonical_category": c,
            "category_raw": label,
            "category_kind": canon2kind[c],
            "value_type": vtype,
            "baseline_median": BASELINE_MEDIAN.get(c, 3.0),
        })
    cat_df = pd.DataFrame(rows).sort_values("canonical_category").reset_index(drop=True)
    non_count = cat_df[cat_df.value_type != "count"]
    if not non_count.empty:
        print(f"  NOTE: {len(non_count)} representative labels classify as non-count under "
              f"add_value_type.classify(): {non_count[['canonical_category','category_raw','value_type']].to_dict('records')}")
    return cat_df


def province_seasonal_arrays(provinces: list[str], week_of_year: np.ndarray):
    """(n_prov, n_week) monsoon proxy and its 4-week-lagged version."""
    n_p, n_w = len(provinces), len(week_of_year)
    circ = np.minimum(np.abs(week_of_year[None, :] - 30), 53 - np.abs(week_of_year[None, :] - 30))
    bump = np.exp(-0.5 * (circ / 6.0) ** 2)
    dry = np.array([PROVINCE_DRY_MM[p] for p in provinces])[:, None]
    mon = np.array([PROVINCE_MONSOON_MM[p] for p in provinces])[:, None]
    R = dry + (mon - dry) * bump  # (n_p, n_w)

    lag_woy = ((week_of_year - 4 - 1) % 53) + 1
    circ_lag = np.minimum(np.abs(lag_woy[None, :] - 30), 53 - np.abs(lag_woy[None, :] - 30))
    bump_lag = np.exp(-0.5 * (circ_lag / 6.0) ** 2)
    R_lag = dry + (mon - dry) * bump_lag
    # normalize each province's lagged proxy to a 0..1-ish multiplier band
    R_lag_norm = 0.35 + 1.4 * (R_lag - dry) / np.maximum(mon - dry, 1e-6)
    return R, R_lag_norm


def winter_resp_array(provinces: list[str], week_of_year: np.ndarray):
    circ = np.minimum(np.abs(week_of_year - 2), 53 - np.abs(week_of_year - 2))
    bump = np.exp(-0.5 * (circ / 7.0) ** 2)
    base = 0.5 + 1.1 * bump  # (n_w,)
    mult = np.array([PROVINCE_WINTER_RESP_MULT[p] for p in provinces])[:, None]
    return base[None, :] * mult  # (n_p, n_w)


def covid_envelope(years: np.ndarray, week_of_year: np.ndarray, winter: np.ndarray):
    """winter: (n_p, n_w) winter-respiratory shape, reused for wave timing."""
    tau = (years - 2020) * 52.0 + (week_of_year - 10)  # weeks since 2020-W10
    scale = np.where(tau < 0, 0.02, 0.3 + 3.0 * np.exp(-np.maximum(tau, 0) / 120.0))
    return winter * scale[None, :]


def generic_seasonal(category: str, week_of_year: np.ndarray) -> np.ndarray:
    h = int(hashlib.sha1(category.encode()).hexdigest(), 16)
    phase = h % 53
    amp = 0.15 + 0.1 * ((h // 53) % 5) / 4.0  # 0.15..0.25
    return 1.0 + amp * np.cos(2 * np.pi * (week_of_year - phase) / 53.0)


def generate_disease(gaz: pd.DataFrame) -> Path:
    print("\n=== [3/3] disease panel (largest output) ===")
    real_path = GOLD / "gold_disease_panel_typed.parquet"
    real = pd.read_parquet(real_path)
    real_cols = list(real.columns)
    real_dtypes = real.dtypes

    cat_df = build_category_table()
    print(f"  {len(cat_df)} in-scope canonical categories "
          f"({(cat_df.value_type == 'count').sum()} count / "
          f"{(cat_df.value_type != 'count').sum()} non-count)")

    weeks = iso_epiweeks(DISEASE_EPIWEEK_START, DISEASE_EPIWEEK_END)
    n_w = len(weeks)
    years = np.array([w[0] for w in weeks])
    week_of_year = np.array([w[1] for w in weeks])
    epiweek_ids = [w[2] for w in weeks]
    week_start = [w[3] for w in weeks]
    print(f"  epiweek spine: {n_w} weeks, {epiweek_ids[0]} .. {epiweek_ids[-1]}")

    districts = gaz.sort_values("pcode").reset_index(drop=True)
    n_d = len(districts)
    provinces = districts["province_en"].tolist()
    prov_list = sorted(set(provinces))
    prov_idx = np.array([prov_list.index(p) for p in provinces])
    print(f"  district grid: {n_d} districts across {len(prov_list)} provinces")

    pop = districts["population_filled"].to_numpy()
    dscale_all = np.clip((pop / np.median(pop)) ** 0.35, 0.3, 3.0)
    report_factor_all = np.clip(RNG.lognormal(0, 0.25, size=n_d), 0.4, 2.5)

    R, R_lag_norm = province_seasonal_arrays(prov_list, week_of_year)          # (n_p, n_w)
    winter = winter_resp_array(prov_list, week_of_year)                        # (n_p, n_w)
    covid = covid_envelope(years, week_of_year, winter)                        # (n_p, n_w)

    pub_date = [
        (datetime.date.fromisoformat(ws) + datetime.timedelta(days=7)).isoformat()
        for ws in week_start
    ]

    n_p = len(prov_list)
    seasonal_cache: dict[str, np.ndarray] = {}
    for _, r in cat_df.iterrows():
        c = r["canonical_category"]
        if c in VECTOR_BORNE:
            seasonal_cache[c] = R_lag_norm  # (n_p, n_w)
        elif c in WINTER_RESPIRATORY:
            seasonal_cache[c] = winter
        elif c in COVID_SPECIAL:
            seasonal_cache[c] = np.clip(covid, 0.02, None)
        else:
            g = generic_seasonal(c, week_of_year)  # (n_w,)
            seasonal_cache[c] = np.tile(g[None, :], (n_p, 1))

    out_path = OUT / "gold_disease_panel_synthetic_typed.parquet"
    first_write = True
    total_rows = 0
    t0 = time.time()

    CHUNK = 8  # categories per parquet-append chunk, to bound peak memory

    cat_rows = list(cat_df.itertuples(index=False))
    for start in range(0, len(cat_rows), CHUNK):
        chunk_frames = []
        for row in cat_rows[start:start + CHUNK]:
            c = row.canonical_category
            seas_pc = seasonal_cache[c][prov_idx, :]  # (n_d, n_w)
            lam = (row.baseline_median
                   * dscale_all[:, None]
                   * report_factor_all[:, None]
                   * seas_pc)
            lam = np.clip(lam, 0.02, None)
            p = NB_DISPERSION_K / (NB_DISPERSION_K + lam)
            vals = RNG.negative_binomial(NB_DISPERSION_K, p).astype(np.float64)

            d_idx, w_idx = np.meshgrid(np.arange(n_d), np.arange(n_w), indexing="ij")
            d_flat, w_flat = d_idx.ravel(), w_idx.ravel()

            frame = pd.DataFrame({
                "admin_level": "district",
                "district_raw": districts["district_en"].to_numpy()[d_flat],
                "province": np.array(provinces)[d_flat],
                "epi_year": np.array(years, dtype="float64")[w_flat],
                "epi_week": [f"{week_of_year[j]:02d}" for j in w_flat],
                "epiweek_id": np.array(epiweek_ids, dtype=object)[w_flat],
                "category_raw": row.category_raw,
                "value": vals.ravel(),
                "value_status": "reported",
                "is_total": False,
                "orientation": "district_rows",
                "source": "synthetic",
                "source_file": "synthetic_generator_v1",
                "table_no": 0,
                "table_caption": "Synthetic complete disease panel (see pipeline/gold_synthetic/README.md)",
                "publication_date": np.array(pub_date, dtype=object)[w_flat],
                "is_cumulative": False,
                "cumulative_start_week": np.nan,
                "cumulative_end_week": np.nan,
                "value_type": row.value_type,
            })
            chunk_frames.append(frame)

        chunk_df = pd.concat(chunk_frames, ignore_index=True)
        chunk_df = chunk_df[real_cols]
        for col in real_cols:
            target_dtype = real_dtypes[col]
            if chunk_df[col].dtype != target_dtype:
                chunk_df[col] = chunk_df[col].astype(target_dtype)

        if first_write:
            chunk_df.to_parquet(out_path, index=False, engine="pyarrow")
            first_write = False
        else:
            prev = pd.read_parquet(out_path)
            pd.concat([prev, chunk_df], ignore_index=True)[real_cols].to_parquet(out_path, index=False, engine="pyarrow")
        total_rows += len(chunk_df)
        print(f"  ... categories {start + 1}-{min(start + CHUNK, len(cat_rows))}/{len(cat_rows)} "
              f"written, running total {total_rows:,} rows ({time.time() - t0:.0f}s elapsed)")

    print(f"  wrote {out_path} ({total_rows:,} rows, real had {len(real):,})")
    check = verify_written(out_path, real_cols, real_dtypes, "disease")
    assert check.value_status.eq("reported").all()
    assert check.admin_level.eq("district").all()
    assert check.district_raw.nunique() == n_d
    assert check.epiweek_id.nunique() == n_w
    assert check.category_raw.nunique() == len(cat_df)
    assert check.isna().sum()[["value", "epi_year", "epiweek_id"]].sum() == 0
    return out_path


def main():
    t0 = time.time()
    print("=== CHIP synthetic gold-layer generator ===")
    print(f"seed={SEED}")
    gaz = load_gazetteer()
    print(f"gazetteer: {len(gaz)} districts loaded")

    generate_climate(gaz)
    generate_vector(gaz)
    generate_disease(gaz)

    print(f"\n=== Done in {time.time() - t0:.1f}s ===")


if __name__ == "__main__":
    main()
