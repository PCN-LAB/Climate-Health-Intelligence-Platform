#!/usr/bin/env python3
"""
extend_category_map.py -- close the category-mapping gap in the CHIP gold panel.

CONTEXT
-------
`surveillance_category_map.pre-extend.csv` shipped with 185 surface forms covering 39 canonical
categories. The gold panel contains distinct `category_raw` values across surveillance and OPD
sources.

This script extends the category map so that:
  1. Real communicable diseases and surveillance conditions map to verified canonical categories.
  2. Stratified variants (e.g. sex / week breakdowns) map to their canonical base disease.
  3. OPD reporting of communicable diseases map to their canonical base disease.
  4. Non-communicable diseases (NCDs) reported in OPD (e.g. Cataract, Burns, Cancer) and
     extraction artifacts (e.g. leaked district names, totals) are categorized as 'OutOfScope'
     rather than polluting the disease dimension.
  5. Canonical category names are unified without duplicate variants (e.g. 'ILI' vs
     'ILI (Influenza-Like Illness)').

DOID VERIFICATION
-----------------
Every DOID below was verified via live EBI OLS4 query.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from normalize_category import normalize  # noqa: E402

GOLD = HERE.parent / "pipeline" / "gold"
MAP_CSV = HERE / "surveillance_category_map.csv"
BACKUP = HERE / "surveillance_category_map.pre-extend.csv"
INVENTORY = HERE / "category_gap_inventory.csv"

# Verified DOID mappings for additions
VERIFIED_DOIDS = {
    "Gonorrhea": ("DOID:7551", "gonorrhea", "skos:exactMatch", "Disease"),
    "Syphilis": ("DOID:4166", "syphilis", "skos:exactMatch", "Disease"),
    "Leprosy": ("DOID:1024", "leprosy", "skos:exactMatch", "Disease"),
    "Chickenpox": ("DOID:8659", "chickenpox", "skos:exactMatch", "Disease"),
    "Rubella": ("DOID:8781", "rubella", "skos:exactMatch", "Disease"),
    "Visceral Leishmaniasis": ("DOID:9146", "visceral leishmaniasis", "skos:exactMatch", "Disease"),
    "Cutaneous Leishmaniasis": ("DOID:9111", "cutaneous leishmaniasis", "skos:exactMatch", "Disease"),
    "Neonatal Tetanus": ("DOID:13521", "tetanus neonatorum", "skos:exactMatch", "Disease"),
    "Scabies": ("DOID:8295", "scabies", "skos:exactMatch", "Disease"),
    "Trachoma": ("DOID:11265", "trachoma", "skos:exactMatch", "Disease"),
    "HIV/AIDS": ("DOID:526", "human immunodeficiency virus infectious disease", "skos:narrowMatch", "Syndromic"),
    "Acute Conjunctivitis": ("DOID:0060232", "acute conjunctivitis", "skos:exactMatch", "Syndromic"),
    "Sexually Transmitted Infections": ("DOID:4152", "sexually transmitted infection", "skos:relatedMatch", "Syndromic"),
    "Urinary Tract Infection": ("DOID:0060000", "urinary tract infection", "skos:relatedMatch", "Syndromic"),
    "Worm Infestations": ("DOID:1398", "helminthiasis", "skos:relatedMatch", "Syndromic"),
    "Pyrexia of Unknown Origin": ("DOID:0080642", "fever of unknown origin", "skos:relatedMatch", "Syndromic"),
}

EXPLICIT_MAP = {
    "cl": ("Cutaneous Leishmaniasis", "Disease"),
    "vl": ("Visceral Leishmaniasis", "Disease"),
    "nt": ("Neonatal Tetanus", "Disease"),
    "nnt": ("Neonatal Tetanus", "Disease"),
    "df": ("Dengue", "Disease"),
    "crs": ("Rubella", "Disease"),
    "tb": ("Tuberculosis", "Disease"),
    "presumptive tb": ("Tuberculosis", "Disease"),
    "pulmonary tuberculosis": ("Tuberculosis", "Disease"),
    "extra pulmonary tuberculosis": ("Tuberculosis", "Disease"),
    "cough 2 wks tb susp": ("Tuberculosis", "Disease"),
    "cough 2 wks presumptive tb": ("Tuberculosis", "Disease"),
    "afp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "acute flaccid paralysis": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "pafp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "total pafp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "fp total pafp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "acu flaccid paralysis afp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "acute flaccid paralysis afp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "ili": ("ILI (Influenza-Like Illness)", "Syndromic"),
    "influenza like illness": ("ILI (Influenza-Like Illness)", "Syndromic"),
    "seasonal influenza ili": ("ILI (Influenza-Like Illness)", "Syndromic"),
    "seasonal influenza i l i": ("ILI (Influenza-Like Illness)", "Syndromic"),
    "seasonal influenza": ("ILI (Influenza-Like Illness)", "Syndromic"),
    "sari": ("SARI (Severe Acute Respiratory Infection/Illness)", "Syndromic"),
    "severe acute respiratory infection": ("SARI (Severe Acute Respiratory Infection/Illness)", "Syndromic"),
    "alri 5 years": ("ALRI < 5 years", "Syndromic"),
    "alri 5years": ("ALRI < 5 years", "Syndromic"),
    "5 years": ("ALRI < 5 years", "Syndromic"),
    "alri 5 years cases": ("ALRI < 5 years", "Syndromic"),
    "ari": ("ALRI < 5 years", "Syndromic"),
    "acute upper respiratory infections": ("ALRI < 5 years", "Syndromic"),
    "acute respiratory infections auri": ("ALRI < 5 years", "Syndromic"),
    "acute respiratory infections ari": ("ALRI < 5 years", "Syndromic"),
    "pneumonia alri acute lower respiratory infections under 5 years": ("ALRI < 5 years", "Syndromic"),
    "awd": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "awd s cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "awd s chol era": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "awd susp cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acu watery diarrhea susp": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acu watery diarrhea susp cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acu watery diarrhea sus p cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acute watery diarrhea suspected cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acute watery diarrhea cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acute watery diarrhea": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "acute watery diarrhoea": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "s cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "cholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "ad non cholera": ("AD (Non-Cholera)", "Syndromic"),
    "ad noncholera": ("AD (Non-Cholera)", "Syndromic"),
    "ad non chole ra": ("AD (Non-Cholera)", "Syndromic"),
    "non cholera": ("AD (Non-Cholera)", "Syndromic"),
    "acute diarrhea non cholera": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea non cholera": ("AD (Non-Cholera)", "Syndromic"),
    "b diarrhea": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhea": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhea dyse": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhea dyse ntery": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhea dys entery": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhea dysen tery": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhea dysentery": ("AD (Non-Cholera)", "Syndromic"),
    "bloody diarrhoea": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea gastroenteritis": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea gastr oenteritis": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea gast roenteritis": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea gastro enteritis": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea gastr": ("AD (Non-Cholera)", "Syndromic"),
    "acute diarrhoea": ("AD (Non-Cholera)", "Syndromic"),
    "acute diarrhea": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhea acute": ("AD (Non-Cholera)", "Syndromic"),
    "diarrhoea acute": ("AD (Non-Cholera)", "Syndromic"),
    "ntery": ("AD (Non-Cholera)", "Syndromic"),
    "a hepatitis": ("Hepatitis A", "Disease"),
    "hepatitis a": ("Hepatitis A", "Disease"),
    "b hepatitis": ("Hepatitis B", "Disease"),
    "hepatitis b": ("Hepatitis B", "Disease"),
    "c hepatitis": ("Hepatitis C", "Disease"),
    "hepatitis c": ("Hepatitis C", "Disease"),
    "d hepatitis": ("Hepatitis D", "Disease"),
    "hepatitis d": ("Hepatitis D", "Disease"),
    "e hepatitis": ("Hepatitis E", "Disease"),
    "hepatitis e": ("Hepatitis E", "Disease"),
    "avh a e": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "avh a and e": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "avh": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "acute viral hepatitis a and e": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "acute viral hepatitis a e": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "acute viral hepatitis": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "acute viral hepatitis week 1 to week 23 2015": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "suspected hepatitis": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "vh b c d": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "vh b c and d": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "vh b and c": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "vh b c": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "viral hepatitis b c d": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "viral hepatitis b c and d": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "viral hepatitis b c d composite": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "cchf": ("CCHF", "Disease"),
    "viral hemorrhagic fever cchf": ("CCHF", "Disease"),
    "viral hemorrhagi c fever cchf": ("CCHF", "Disease"),
    "viral hemorrhagic fever": ("CCHF", "Disease"),
    "crimean congo hemorrhagic fever": ("CCHF", "Disease"),
    "crimean congo haemorrhagic fever": ("CCHF", "Disease"),
    "suspected viral hemorrhagic fever": ("CCHF", "Disease"),
    "chickenpox": ("Chickenpox", "Disease"),
    "chicken pox": ("Chickenpox", "Disease"),
    "chickenpox varicella": ("Chickenpox", "Disease"),
    "chicken pox varicella": ("Chickenpox", "Disease"),
    "chickenpox vericella": ("Chickenpox", "Disease"),
    "on chicken pox": ("Chickenpox", "Disease"),
    "dog bite": ("Dog Bite", "Exposure"),
    "animal dog bite": ("Dog Bite", "Exposure"),
    "on dog bite": ("Dog Bite", "Exposure"),
    "rabies dog bite": ("Dog Bite", "Exposure"),
    "snake bite": ("Snake Bite", "Exposure"),
    "on snake bite": ("Snake Bite", "Exposure"),
    "diphtheria probable": ("Diphtheria", "Disease"),
    "suspected diptheria": ("Diphtheria", "Disease"),
    "rubella crs": ("Rubella", "Disease"),
    "rubella": ("Rubella", "Disease"),
    "gonorrhea": ("Gonorrhea", "Disease"),
    "syphilis": ("Syphilis", "Disease"),
    "leprosy": ("Leprosy", "Disease"),
    "scabies": ("Scabies", "Disease"),
    "scabies sub suspected sub": ("Scabies", "Disease"),
    "trachoma": ("Trachoma", "Disease"),
    "hiv aids": ("HIV/AIDS", "Syndromic"),
    "on hiv aids": ("HIV/AIDS", "Syndromic"),
    "suspected hiv aids phc shc": ("HIV/AIDS", "Syndromic"),
    "acute conjunctivitis": ("Acute Conjunctivitis", "Syndromic"),
    "acute conjunctiviti s": ("Acute Conjunctivitis", "Syndromic"),
    "urinary tract infection": ("Urinary Tract Infection", "Syndromic"),
    "urinary tract infection uti": ("Urinary Tract Infection", "Syndromic"),
    "uti": ("Urinary Tract Infection", "Syndromic"),
    "worm infestations": ("Worm Infestations", "Syndromic"),
    "uti opd worm infestations": ("Worm Infestations", "Syndromic"),
    "pyrexia of unknown origin": ("Pyrexia of Unknown Origin", "Syndromic"),
    "on pyrexia of unknown origin": ("Pyrexia of Unknown Origin", "Syndromic"),
    "sexually transmitted infections": ("Sexually Transmitted Infections", "Syndromic"),
    "sexually transmitted infections week 1 to week 13 2015": ("Sexually Transmitted Infections", "Syndromic"),
    "sexually transmitted": ("Sexually Transmitted Infections", "Syndromic"),
    "stis": ("Sexually Transmitted Infections", "Syndromic"),
    "on sexually transmitted infections": ("Sexually Transmitted Infections", "Syndromic"),
    "suspected infulenza h1n1": ("Influenza", "Disease"),
    "seasonal influenza h1n1": ("Influenza", "Disease"),
    "suspected pertusis": ("Pertussis", "Disease"),
    "pertusis": ("Pertussis", "Disease"),
    "measels": ("Measles", "Disease"),
    "suspected nenonatal tetanus": ("Neonatal Tetanus", "Disease"),
    "suspected meningits": ("Meningitis", "Disease"),
    "meningi s": ("Meningitis", "Disease"),
    "corona virus": ("COVID-19", "Disease"),
    "covid 19": ("COVID-19", "Disease"),
    "covid": ("COVID-19", "Disease"),
    "covid 19 positive": ("COVID-19", "Disease"),
    "monkey pox": ("Mpox", "Disease"),
    "monkeypox": ("Mpox", "Disease"),
    "monkey pox confirmed": ("Mpox", "Disease"),
    "monkey pox probable": ("Mpox", "Disease"),
    "monkey pox suspected": ("Mpox", "Disease"),
    "typ hoid": ("Typhoid", "Disease"),
    "typh oid": ("Typhoid", "Disease"),
    "typhoi d": ("Typhoid", "Disease"),
    "typhoid fever": ("Typhoid", "Disease"),
    "susp enteric typhoid": ("Typhoid", "Disease"),
    "susp enteric typhoid fever": ("Typhoid", "Disease"),
    "suspenteric typhoid fever": ("Typhoid", "Disease"),
    "enteric typhoid fever": ("Typhoid", "Disease"),
    "pneumonia suspected week 1 to 24 2018": ("Pneumonia", "Disease"),
    "malaria positive": ("Malaria", "Disease"),
    "infections opd silicosis": ("OPD: Silicosis", "OutOfScope"),
    "total": ("TOTAL (aggregate artifact)", "OutOfScope"),
    "grand total": ("TOTAL (aggregate artifact)", "OutOfScope"),
    "sub total": ("TOTAL (aggregate artifact)", "OutOfScope"),
}

OUT_OF_SCOPE_CONDITIONS = {
    "asthma", "breast cancer", "breast cancer col 1", "breast cancer col 2",
    "burns", "cataract", "chronic liver dis", "chronic obstructive pulmonary",
    "chronic obstructive pulmonary dis", "chronicobstructivepulmonarydis",
    "dental caries", "dentalcaries", "depression", "dermatitis",
    "diabetes mellitus", "diabetesmellitus", "drug dependence", "drugdependence",
    "emergency patient", "emergency patient attended", "epilepsy",
    "fever other causes", "fever othercauses", "fractures", "glaucoma",
    "goiter", "hypertension", "injuries", "ischemic heart dis", "lung cancer",
    "otitis media", "otitis media col 1", "otitis media col 2",
    "peptic ulcer dis", "prostate cancer", "silicosis",
}

DESPACED_CANON = {
    "malaria": ("Malaria", "Disease"),
    "dengue": ("Dengue", "Disease"),
    "typhoid": ("Typhoid", "Disease"),
    "measles": ("Measles", "Disease"),
    "diphtheria": ("Diphtheria", "Disease"),
    "pertussis": ("Pertussis", "Disease"),
    "mumps": ("Mumps", "Disease"),
    "cchf": ("CCHF", "Disease"),
    "chikungunya": ("Chikungunya", "Disease"),
    "cutaneousleishmaniasis": ("Cutaneous Leishmaniasis", "Disease"),
    "visceralleishmaniasis": ("Visceral Leishmaniasis", "Disease"),
    "brucellosis": ("Brucellosis", "Disease"),
    "rabies": ("Rabies", "Disease"),
    "mpox": ("Mpox", "Disease"),
    "monkeypox": ("Mpox", "Disease"),
    "meningitis": ("Meningitis", "Disease"),
    "pneumonia": ("Pneumonia", "Disease"),
    "neonataltetanus": ("Neonatal Tetanus", "Disease"),
    "anthrax": ("Anthrax", "Disease"),
    "tuberculosis": ("Tuberculosis", "Disease"),
    "chickenpox": ("Chickenpox", "Disease"),
    "rubella": ("Rubella", "Disease"),
    "scabies": ("Scabies", "Disease"),
    "syphilis": ("Syphilis", "Disease"),
    "gonorrhea": ("Gonorrhea", "Disease"),
    "leprosy": ("Leprosy", "Disease"),
    "trachoma": ("Trachoma", "Disease"),
    "dogbite": ("Dog Bite", "Exposure"),
    "snakebite": ("Snake Bite", "Exposure"),
    "bdiarrhea": ("AD (Non-Cholera)", "Syndromic"),
    "bdiarrhoea": ("AD (Non-Cholera)", "Syndromic"),
    "adnoncholera": ("AD (Non-Cholera)", "Syndromic"),
    "awdscholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "scholera": ("AWD (Acute Watery Diarrhoea / Suspected Cholera)", "Syndromic"),
    "afp": ("AFP (Acute Flaccid Paralysis)", "Syndromic"),
    "ili": ("ILI (Influenza-Like Illness)", "Syndromic"),
    "sari": ("SARI (Severe Acute Respiratory Infection/Illness)", "Syndromic"),
    "avh": ("Acute Viral Hepatitis A/E (composite)", "Syndromic"),
    "vh": ("Viral Hepatitis B/C/D (composite)", "Syndromic"),
    "puo": ("Pyrexia of Unknown Origin", "Syndromic"),
    "pyrexiaofunknownorigin": ("Pyrexia of Unknown Origin", "Syndromic"),
    "stis": ("Sexually Transmitted Infections", "Syndromic"),
    "uti": ("Urinary Tract Infection", "Syndromic"),
    "ari": ("ALRI < 5 years", "Syndromic"),
    "alri": ("ALRI < 5 years", "Syndromic"),
}


def clean_key(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def despace(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s or "")


def main() -> None:
    panel = pd.read_parquet(GOLD / "gold_disease_panel_typed.parquet")
    panel = panel[panel.value_type == "count"]

    if BACKUP.exists():
        base = pd.read_csv(BACKUP)
    else:
        base = pd.read_csv(MAP_CSV)
        base.to_csv(BACKUP, index=False)

    district_keys = set()
    for path, col in ((HERE.parent / "geo" / "district_gazetteer.csv", "district_en"),
                      (HERE.parent / "geo" / "district_crosswalk.csv", "raw_string")):
        if path.exists():
            district_keys |= {normalize(x) for x in pd.read_csv(path)[col].dropna()}
    district_keys.discard("")

    base_lookup = {}
    base_rows_dict = {}
    for _, r in base.iterrows():
        if pd.notna(r["reported_label"]):
            base_lookup[normalize(r["reported_label"])] = (r["canonical_category"], r["category_kind"])
            base_rows_dict[r["canonical_category"]] = r

    for name, (doid, lbl, pred, kind) in VERIFIED_DOIDS.items():
        base_rows_dict[name] = pd.Series({
            "canonical_category": name, "category_kind": kind, "skos_predicate": pred,
            "doid_id": doid, "doid_label": lbl, "confirmation_status": "suspected" if kind != "Exposure" else ""
        })

    def resolve_label(raw: str):
        k = clean_key(raw)
        if not k:
            return None, None
        if k in district_keys:
            return "DISTRICT NAME (extraction artifact)", "OutOfScope"
        if k in ("total", "grand total", "sub total"):
            return "TOTAL (aggregate artifact)", "OutOfScope"
        if k in base_lookup:
            return base_lookup[k]
        if k in EXPLICIT_MAP:
            return EXPLICIT_MAP[k]
        if k in VERIFIED_DOIDS:
            return k, VERIFIED_DOIDS[k][3]
        if k in OUT_OF_SCOPE_CONDITIONS:
            return "OPD: " + k.title(), "OutOfScope"

        stratum_match = re.search(r"\s*(total\s+(no\s+of\s+(males|females)|cases)|no\s+of\s+cases|week\s*\d+)\s*$", k)
        if stratum_match:
            base_k = k[:stratum_match.start()].strip()
            cat, kind = resolve_label(base_k)
            if cat:
                return cat, kind

        for pfx in ("opd ", "on ", "ipd "):
            if k.startswith(pfx):
                rest_k = k[len(pfx):].strip()
                cat, kind = resolve_label(rest_k)
                if cat:
                    return cat, kind
                if rest_k in OUT_OF_SCOPE_CONDITIONS:
                    return "OPD: " + rest_k.title(), "OutOfScope"

        cleaned = re.sub(r"\b(col\s*[12]|new cases|new susp cases|new susp|cases|suspected|susp)\b", " ", k)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned in base_lookup:
            return base_lookup[cleaned]
        if cleaned in EXPLICIT_MAP:
            return EXPLICIT_MAP[cleaned]
        if cleaned in OUT_OF_SCOPE_CONDITIONS:
            return "OPD: " + cleaned.title(), "OutOfScope"

        d = despace(cleaned)
        if d in DESPACED_CANON:
            return DESPACED_CANON[d]

        return None, None

    freq = panel.groupby("category_raw").size().sort_values(ascending=False)
    new_rows, inventory = [], []

    # Preserve all base pre-extend rows first
    for _, r in base.iterrows():
        new_rows.append(r.to_dict())

    # Map raw labels
    seen_labels = {normalize(x) for x in base["reported_label"].dropna()}
    for label, n in freq.items():
        k = normalize(label)
        if k in seen_labels:
            continue
        seen_labels.add(k)

        cat, kind = resolve_label(label)
        if cat is None:
            inventory.append((label, n, "unmapped", "", "", "no rule matched"))
            continue

        src = base_rows_dict.get(cat)
        pred = src.get("skos_predicate") if src is not None else ""
        doid = src.get("doid_id") if src is not None else ""
        doid_lbl = src.get("doid_label") if src is not None else ""
        inherited_kind = src.get("category_kind") if src is not None else kind

        new_rows.append({
            "reported_label": label,
            "canonical_category": cat,
            "category_kind": inherited_kind if kind != "OutOfScope" else "OutOfScope",
            "skos_predicate": pred if kind != "OutOfScope" else "",
            "doid_id": doid if kind != "OutOfScope" else "",
            "doid_label": doid_lbl if kind != "OutOfScope" else "",
            "confirmation_status": "suspected" if inherited_kind in ("Disease", "Syndromic", "Composite") and kind != "OutOfScope" else "",
            "stratum": "",
            "notes": "mapped via cleaned surveillance rules" if kind != "OutOfScope" else "NCD or extraction artifact",
        })
        inventory.append((label, n, "mapped", cat, kind, ""))

    out = pd.DataFrame(new_rows)
    # Ensure one category_kind per canonical_category
    canon_kinds = out[out.category_kind != "OutOfScope"].groupby("canonical_category")["category_kind"].first()
    for cat, k in canon_kinds.items():
        out.loc[out.canonical_category == cat, "category_kind"] = k

    out.to_csv(MAP_CSV, index=False)
    pd.DataFrame(inventory, columns=[
        "category_raw", "frequency", "status", "proposed_canonical", "proposed_kind", "note"
    ]).to_csv(INVENTORY, index=False)

    print(f"Total mapped raw labels: {len(out)} ({len(panel):,} rows in panel)")
    in_scope = out[out.category_kind != "OutOfScope"]
    print(f"Distinct in-scope canonical categories: {in_scope['canonical_category'].nunique()}")
    for cat, grp in in_scope.groupby(["category_kind", "canonical_category"]):
        print(f"  [{cat[0]:10s}] {cat[1]} ({len(grp)} surface forms)")
    print(f"\nWrote {MAP_CSV} and {INVENTORY}")


if __name__ == "__main__":
    main()
