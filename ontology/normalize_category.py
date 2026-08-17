#!/usr/bin/env python3
"""
normalize_category.py -- surface-form normalization for CHIP disease-category
labels (`category_raw` in the gold panels, `reported_label` in
`surveillance_category_map.csv`).

Why this exists
----------------
The gold disease panel contains 553 distinct `category_raw` strings, but a
large share of that count is pure typographic/OCR noise from PDF table
extraction -- not real vocabulary variance. E.g. these are ONE category:

    "AD (Non- Cholera)"   8,924
    "AD (non- cholera)"   2,351
    "AD (Non-Cholera)"    1,495

    "AWD (S. Cholera)"    2,221
    "AWD (S.Cholera)"     2,070

    "AVH (A & E)"         2,368
    "AVH (A&E)"           2,290

    "ALRI < 5 years"     11,800
    "ALRI <5 Years"       2,690

`normalize()` maps every member of a group like this to one identical key, so
the join in build_kg.py (and any curation pass over
`surveillance_category_map.csv`) operates in normalized space instead of
literal-string space.

What it does (in order)
------------------------
1. Unicode NFKC normalization -- collapses PDF-extraction artifacts such as
   non-breaking spaces (U+00A0), en/em dashes, and other compatibility
   variants down to their plain-ASCII equivalents *before* any regex touches
   the string (NFKC turns NBSP into a plain space, for instance).
2. Case-folding (`.lower()`).
3. Whitespace collapsing -- any run of whitespace, INCLUDING embedded
   newlines/tabs from multi-line PDF table header cells, collapses to a
   single space; leading/trailing whitespace is stripped.
4. Dash normalization -- en dash / em dash -> hyphen, then all whitespace
   *around* a hyphen is removed ("Non- Cholera" / "Non -Cholera" / "Non - Cholera"
   all become "non-cholera").
5. "&" <-> "and" -- "&" (with or without surrounding spaces) becomes " and "
   (with single spaces), so "A & E" and "A&E" converge.
6. "<" spacing -- whitespace around "<" is removed ("< 5" / "<5" both become
   "<5").
7. Period spacing -- whitespace immediately after a "." is removed ("S. Cholera"
   -> "s.cholera", matching "S.Cholera"); a single trailing "." at the very
   end of the label is dropped ("Susp Malaria." -> "susp malaria").
8. Parenthesis-adjacent whitespace is trimmed ("( x" -> "(x", "x )" -> "x)").
9. Final whitespace re-collapse (some of the above steps can introduce a stray
   double space) and strip.

Deliberately NOT done: this function does not stem/lemmatize, does not
reorder tokens, does not strip stopwords, and does not fix genuine
misspellings ("Pertusis" vs "Pertussis") -- those are real vocabulary
variants, curated by hand in `surveillance_category_map.csv`'s `notes`
column, not something a generic normalizer should silently paper over.

Usage
-----
    from normalize_category import normalize
    normalize("AD (Non- Cholera)") == normalize("AD (Non-Cholera)")  # True

Apply the SAME function to both sides of a join: the panel's `category_raw`
values AND the map's `reported_label` values. Matching then happens in
normalized space; the emitted graph/report still uses the original literal
strings for provenance (`chip:sourceRow`, CSV `reported_label`), only the
*lookup key* is normalized.
"""
import re
import unicodedata

_WS_RE = re.compile(r"\s+")
_DASH_WS_RE = re.compile(r"\s*-\s*")
_AMP_RE = re.compile(r"\s*&\s*")
_LT_WS_RE = re.compile(r"\s*<\s*")
_PERIOD_WS_RE = re.compile(r"\.\s+")
_PAREN_OPEN_WS_RE = re.compile(r"\(\s+")
_PAREN_CLOSE_WS_RE = re.compile(r"\s+\)")


def normalize(label):
    """Normalize a disease-category surface form to a matching key.

    Returns None for None/NaN input (pandas float NaN included, so callers
    can `.map(normalize)` a column with missing values without a separate
    isna() guard). Returns "" for an empty/whitespace-only string.
    """
    if label is None:
        return None
    try:
        if label != label:  # NaN != NaN
            return None
    except Exception:
        pass

    s = str(label)
    # Strip Unicode control (Cc) and format (Cf) characters BEFORE anything else.
    # PDF table extraction leaks raw control bytes into header cells -- measured: 56
    # distinct labels / 9,467 panel rows carry a literal U+0002 (STX), e.g.
    # 'OPD\x02 Susp pertussis'. NFKC does not remove these and `\s` does not match
    # them, so without this step such a label silently fails every downstream regex
    # and lands in the unmapped bucket looking like genuine unknown vocabulary.
    s = "".join(" " if unicodedata.category(c) in ("Cc", "Cf") else c for c in s)
    s = unicodedata.normalize("NFKC", s)
    # NFKC already turns NBSP (U+00A0) into a plain space, but en/em dashes
    # are compatibility-distinct code points, not decomposed by NFKC -- fold
    # them to a plain hyphen explicitly.
    s = s.replace("–", "-").replace("—", "-")
    s = s.lower()
    s = _WS_RE.sub(" ", s).strip()

    s = _DASH_WS_RE.sub("-", s)
    s = _AMP_RE.sub(" and ", s)
    s = _LT_WS_RE.sub("<", s)
    s = _PERIOD_WS_RE.sub(".", s)
    s = _PAREN_OPEN_WS_RE.sub("(", s)
    s = _PAREN_CLOSE_WS_RE.sub(")", s)

    if s.endswith("."):
        s = s[:-1]

    s = _WS_RE.sub(" ", s).strip()
    return s


# ---------------------------------------------------------------------------
# Unit tests (plain asserts -- run this file directly: `python3 normalize_category.py`)
# ---------------------------------------------------------------------------
def _run_tests():
    groups = [
        ["AD (Non- Cholera)", "AD (non- cholera)", "AD (Non-Cholera)"],
        ["AWD (S. Cholera)", "AWD (S.Cholera)"],
        ["AVH (A & E)", "AVH (A&E)"],
        ["ALRI < 5 years", "ALRI <5 Years"],
    ]
    for group in groups:
        keys = {normalize(x) for x in group}
        assert len(keys) == 1, f"group did not collapse to one key: {group} -> {keys}"

    # Non-breaking space + en-dash (typical PDF-extraction artifacts).
    assert normalize("AD (Non– Cholera)") == normalize("AD (Non-Cholera)")
    assert normalize("ALRI <5 years") == normalize("ALRI < 5 years")

    # Embedded newline / tab inside a multi-line header cell.
    assert normalize("ALRI\n< 5\tyears") == normalize("ALRI < 5 years")

    # Control characters leaked from PDF extraction (real case: 56 labels / 9,467 rows).
    assert normalize("OPD\x02 Susp pertussis") == normalize("OPD Susp pertussis")
    assert normalize("Malari\x02a") == normalize("Malari a")
    assert "\x02" not in (normalize("Malaria\x02") or "")
    # NB: 'opd epilepsy' and 'opd-epilepsy' intentionally stay DISTINCT keys here --
    # space and hyphen are not interchangeable in general ("non-cholera" must not
    # become "non cholera"). The OPD prefix rule in extend_category_map.py accepts
    # either separator via `^opd[\s-]+`, which is the right place for that leniency.
    assert normalize("OPD\x02 Epilepsy") == "opd epilepsy"

    # Trailing period.
    assert normalize("Susp Malaria.") == normalize("Susp Malaria")

    # Doubled spaces.
    assert normalize("Susp   Malaria") == normalize("Susp Malaria")

    # Case-folding.
    assert normalize("MEASLES") == normalize("measles") == normalize("Measles")

    # None / NaN passthrough.
    assert normalize(None) is None
    try:
        import math
        assert normalize(math.nan) is None
    except ImportError:
        pass

    # Idempotence.
    for group in groups:
        for x in group:
            k = normalize(x)
            assert normalize(k) == k

    print("normalize_category.py: all tests passed")


if __name__ == "__main__":
    _run_tests()
