import re
from datetime import date

MONTHS = {
    "januar": 1, "februar": 2, "märz": 3, "april": 4, "mai": 5, "juni": 6, "juli": 7,
    "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12,
}


def delivery_range(text):
    """Liest Angaben wie "Lieferzeit: 5-7 Werktage" oder "2 Werktage"."""
    match = re.search(
        r"(\d+)\s*(?:[-–]|bis)?\s*(\d+)?\s*(Werktage?|Arbeitstage?|Tage?)\b", text, re.IGNORECASE
    )
    if match is None:
        return None
    minimum = int(match.group(1))
    maximum = int(match.group(2) or minimum)
    unit = "Werktage" if match.group(3).lower().startswith(("werk", "arbeit")) else "Kalendertage"
    return {"min_days": minimum, "max_days": maximum, "unit": unit, "text": text}


def delivery_date(text, today):
    """Liest "voraussichtliche Lieferung am Freitag, 18. Dezember" relativ zu today."""
    match = re.search(r"(\d{1,2})\.\s*([A-Za-zäÄ]+)(?:\s+(\d{4}))?", text)
    if match is None or match.group(2).lower() not in MONTHS:
        return None
    day, month = int(match.group(1)), MONTHS[match.group(2).lower()]
    year = int(match.group(3)) if match.group(3) else today.year
    expected = date(year, month, day)
    if not match.group(3) and expected < today:
        expected = date(year + 1, month, day)
    days = (expected - today).days
    return {
        "min_days": days, "max_days": days, "unit": "Kalendertage",
        "expected_date": expected.isoformat(), "text": text,
    }
