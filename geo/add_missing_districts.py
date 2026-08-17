#!/usr/bin/env python3
"""
add_missing_districts.py -- add post-2022 districts the COD-AB v01 gazetteer predates.

WHY
---
Four district strings carrying ~3,800 panel rows had no gazetteer entry, not because
matching failed but because the districts did not exist when the boundary set was cut
(`COD-AB v01, valid_on 2022-09-09`). Pakistan kept splitting districts after that date
and the bulletins report the newer ones. This is the boundary-versioning problem ADR-015
anticipates, observed in real data.

EVIDENCE for each decision (all measured from the panel, not assumed):

  Hub    1,331 rows, 2023-2026, Balochistan -- split from Lasbela (PK217)
  Surab  1,271 rows, 2023-2026, Balochistan -- split from Khuzdar (PK213)

  The Waziristan family needed disambiguation. The panel shows:
      NWA                      89 rows  2023-2024
      North Waziristan        914 rows  2024-2026
      SWA                     708 rows  2023-2024
      SWU                     483 rows  2025-2026
      South Waziristan (Lower) 673 rows 2024-2026
      South Waziristan (Upper) 150 rows 2025
  `NWA` is already crosswalked to North Waziristan (PK525) as an alias, and it shows the
  same abbreviation-then-spelled-out transition as SWA. By that symmetry **SWA = South
  Waziristan Agency**, i.e. the PRE-SPLIT whole district = PK530 -- an alias, not a new
  district. **SWU = South Waziristan Upper**, a POST-split child, matching the explicit
  'South Waziristan (Upper)' form that appears from 2025. SWA and SWU never co-occur in
  any single file (0 of 119), which is consistent with a rename-on-split, not two
  concurrent districts.

P-CODE POLICY
-------------
These are NOT official OCHA COD-AB codes and must never masquerade as them (ADR-006
makes COD-AB canonical). Minting the next free number (PK236, PK536, ...) would risk a
silent collision when COD-AB later assigns that number to some other district. Instead
each provisional code is the PARENT code plus a letter suffix -- `PK217A` = the child of
Lasbela. That can never collide with a numeric COD-AB code, and it encodes the lineage
in the key itself.

CENTROIDS are inherited from the parent district and flagged `approximate`. They are
good enough to attach a climate series to, and wrong enough that nobody should quote
them as the district's true centre until real geometry arrives.

Run:  python3 add_missing_districts.py
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
GAZ = HERE / "district_gazetteer.csv"
CW = HERE / "district_crosswalk.csv"

VINTAGE = "CHIP provisional (post COD-AB v01 split; NOT an official COD-AB P-code)"

# child_name -> (parent_pcode, provisional_pcode, province_en, province_pcode, note)
NEW_DISTRICTS = [
    ("Hub",                     "PK217", "PK217A", "Balochistan",        "PK2",
     "split from Lasbela; reported separately from 2023"),
    ("Surab",                   "PK213", "PK213A", "Balochistan",        "PK2",
     "split from Khuzdar; reported separately from 2023"),
    ("South Waziristan Upper",  "PK530", "PK530A", "Khyber Pakhtunkhwa", "PK5",
     "post-2022 split of South Waziristan (PK530); reported as 'SWU' and "
     "'South Waziristan (Upper)' from 2025"),
    ("South Waziristan Lower",  "PK530", "PK530B", "Khyber Pakhtunkhwa", "PK5",
     "post-2022 split of South Waziristan (PK530); reported as "
     "'South Waziristan (Lower)' from 2024"),
]

# raw_string -> (pcode, matched_name, method, needs_review, note)
NEW_ALIASES = [
    ("Hub",   "PK217A", "Hub",   "alias", False, "provisional child district of Lasbela"),
    ("Surab", "PK213A", "Surab", "alias", False, "provisional child district of Khuzdar"),
    ("SWU",   "PK530A", "South Waziristan Upper", "alias", False,
     "abbreviation; matches explicit 'South Waziristan (Upper)' form, 2025+"),
    ("SWA",   "PK530",  "South Waziristan", "alias", True,
     "South Waziristan AGENCY = the PRE-split whole district (2023-24), by symmetry with "
     "NWA->North Waziristan. Review if a source ever uses SWA to mean Lower."),
    ("South Waziristan (Upper)", "PK530A", "South Waziristan Upper", "alias", False,
     "was fuzzy-matched to the pre-split parent PK530; now resolves to the child"),
    ("South Waziristan (Lower)", "PK530B", "South Waziristan Lower", "alias", False,
     "was fuzzy-matched to the pre-split parent PK530; now resolves to the child"),
]


def main() -> None:
    gaz = pd.read_csv(GAZ)
    cw = pd.read_csv(CW)
    for src, dst in ((GAZ, HERE / "district_gazetteer.pre-splits.csv"),
                     (CW, HERE / "district_crosswalk.pre-splits.csv")):
        if not dst.exists():
            shutil.copy(src, dst)

    parents = gaz.set_index("pcode")
    added = []
    for name, parent, pcode, prov, prov_pcode, note in NEW_DISTRICTS:
        if (gaz.pcode == pcode).any():
            continue
        if parent not in parents.index:
            print(f"  WARN: parent {parent} not in gazetteer; skipping {name}")
            continue
        p = parents.loc[parent]
        added.append({
            "pcode": pcode, "district_en": name, "district_ref_name": name,
            "province_en": prov, "province_pcode": prov_pcode,
            "country_pcode": p.get("country_pcode", "PK"),
            "source_of_truth": "CHIP provisional (bulletin-attested, no official geometry)",
            "boundary_vintage": VINTAGE,
            # centroid inherited from parent -- APPROXIMATE, see module docstring
            "centroid_lat": p.get("centroid_lat"), "centroid_lon": p.get("centroid_lon"),
            "area_sqkm": "", "alt_names": "",
            "parent_pcode": parent, "centroid_quality": "approximate (inherited from parent)",
            "lineage_note": note,
        })
    if added:
        gaz = pd.concat([gaz, pd.DataFrame(added)], ignore_index=True)
        gaz.to_csv(GAZ, index=False)

    valid = set(gaz.pcode)
    rows = []
    for raw, pcode, name, method, review, note in NEW_ALIASES:
        if pcode not in valid:
            print(f"  WARN: {pcode} missing from gazetteer; skipping alias {raw!r}")
            continue
        hit = cw.raw_string.astype(str).str.strip() == raw
        if hit.any():   # upgrade the existing unmatched/fuzzy row in place
            cw.loc[hit, ["matched_pcode", "matched_name", "match_method",
                         "needs_review", "note"]] = [pcode, name, method, review, note]
        else:
            rows.append({"raw_string": raw, "source": "NIH", "province_context": "",
                         "frequency": "", "matched_pcode": pcode, "matched_name": name,
                         "match_method": method, "match_score": "",
                         "needs_review": review, "note": note})
    if rows:
        cw = pd.concat([cw, pd.DataFrame(rows)], ignore_index=True)
    cw.to_csv(CW, index=False)

    orphans = set(cw.matched_pcode.dropna()) - valid
    print(f"gazetteer: +{len(added)} districts -> {len(gaz)} total")
    print(f"crosswalk: {len(cw)} rows; still unmatched: "
          f"{(cw.match_method == 'unmatched').sum()}")
    print(f"orphan pcodes (must be 0): {len(orphans)} {sorted(orphans) if orphans else ''}")
    for a in added:
        print(f"  + {a['pcode']:8s} {a['district_en']:24s} (child of {a['parent_pcode']})")


if __name__ == "__main__":
    main()
