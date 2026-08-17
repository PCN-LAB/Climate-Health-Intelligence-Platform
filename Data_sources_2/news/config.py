import os
import re

# Target News Channels mapping to exact verified YouTube channel URLs
CHANNELS = {
    "GeoNews": "https://www.youtube.com/@geonews/videos",
    "ARYNews": "https://www.youtube.com/@ArynewsTvofficial/videos",
    "DunyaNews": "https://www.youtube.com/@DunyanewsOfficial/videos",
    "RohiTV": "https://www.youtube.com/@RohiTV/videos",
    "Abbtak": "https://www.youtube.com/@Abbtak/videos",
    "DawnNews": "https://www.youtube.com/@dawnnewspakistan/videos",
    "LahoreNews": "https://www.youtube.com/@LahoreNewsOfficial/videos"
}

# Date cutoff bounds removed per request: no date limits
START_DATE = None
END_DATE = None

# Folder for separate CSV files per news channel
SCRAPE_FOLDER = "channel_headlines_scrapes"
os.makedirs(SCRAPE_FOLDER, exist_ok=True)

# Central SQLite Database file for parallel tracking & direct DB access
DB_FILE = "geonews.db"

# Exact target time patterns for 12, 3, 6, 9 AM/PM/24-hr/baje/Urdu
TARGET_PATTERN_1 = (
    r"\b(?:0?[369]|12|[۳۶۹]|۱۲)(?::00|\.00)?\s*[^\w\s]*\s*"
    r"(?:a\.?m\.?|p\.?m\.?|noon|midnight|baje|بجے|subh|subah|shaam|sham|raat|rat|dopahar|دوپہر|صبح|شام|رات)\b"
)
TARGET_PATTERN_MILITARY = r"\b(?:00|12|15|18|21)(?::00|\.00)\b"

# Adjacent pattern that explicitly forbids being followed or preceded by a month name (e.g. "Headlines 6 April" must not match 6 as an hour)
MONTHS_REGEX = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december)"
TARGET_PATTERN_ADJACENT = (
    r"\b(?:0?[369]|12|[۳۶۹]|۱۲)\s*(?:[^\w\s]\s*)?headlines?\b(?!\s+(?:of\s+)?" + MONTHS_REGEX + r")|"
    r"\bheadlines?\s*(?:[^\w\s]\s*)?(?:0?[369]|12|[۳۶۹]|۱۲)\b(?!\s*(?:[^\w\s]\s*)?(?:of\s+)?" + MONTHS_REGEX + r")"
)

# Explicit rejection of non-target hours (1, 2, 4, 5, 7, 8, 10, 11 AM/PM/baje) anywhere in the title
NON_TARGET_HOURS_REGEX = (
    r"\b(?:0?[124578]|1[0134679]|2[023]|\d{1,2})(?::00|\.00)?\s*[^\w\s]*\s*"
    r"(?:a\.?m\.?|p\.?m\.?|baje|بجے)\b"
)

def is_target_headline(title: str) -> bool:
    """
    Returns True if the title contains headline keywords ('headline', 'headlines', 'ہیڈلائنز', 'ہیڈلائن', 'خبریں')
    and matches ONLY one of the target times: 12, 3, 6, 9 (AM/PM or 24-hour/Urdu equivalent).
    Explicitly excludes bulletins and prevents date numbers (like '6 April') or non-target hours (like '8AM') from matching.
    """
    if not title:
        return False
    t_lower = title.lower()
    # Exclude 'bulletin' so only exact headline bulletins/news matches are selected
    headline_keywords = ["headline", "headlines", "ہیڈلائنز", "ہیڈلائن", "خبریں"]
    if not any(k in t_lower for k in headline_keywords):
        return False
        
    # If title contains any explicit non-target hour (like 8AM, 7AM, 5AM, 4AM, 2AM, 1AM, 10AM, 11AM),
    # ensure it ALSO has a valid target hour (12, 3, 6, 9), otherwise immediately reject.
    explicit_am_pm = re.findall(NON_TARGET_HOURS_REGEX, title, re.IGNORECASE)
    if explicit_am_pm:
        if not re.search(TARGET_PATTERN_1, title, re.IGNORECASE):
            return False
            
    if re.search(TARGET_PATTERN_1, title, re.IGNORECASE):
        return True
    if re.search(TARGET_PATTERN_MILITARY, title):
        return True
    if re.search(TARGET_PATTERN_ADJACENT, title, re.IGNORECASE):
        # Additional safety check: verify the matched digit isn't right next to a month name
        m = re.search(r"\bheadlines?\s*(?:[^\w\s]\s*)?((?:0?[369]|12|[۳۶۹]|۱۲))\s*([a-zA-Z]+)", title, re.IGNORECASE)
        if m and m.group(2).lower() in ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec", "january", "february", "march", "april", "june", "july", "august", "september", "october", "november", "december"]:
            return False
        return True
        
    return False
