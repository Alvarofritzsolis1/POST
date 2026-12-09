"""Verified payroll defaults, not a legal wage feed or a promise by the employer."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import re

def chile_today():
    return datetime.now(ZoneInfo("America/Santiago")).date()

def ordinary_hours(on: date):
    if on >= date(2028,4,26):
        return 40
    if on >= date(2026,4,26):
        return 42
    if on >= date(2024,4,26):
        return 44
    return 45

def salary_code(options, salary):
    """Only choose a uniquely matching range parsed from actual BNE catalog labels.
    Unknown/ambiguous label formats require human resolution; never guess S02 etc.
    """
    matches = []
    for item in options:
        label = str(item.get("nombre") or "").casefold()
        numbers = [int(re.sub(r"\D", "", x)) for x in re.findall(r"\d{1,3}(?:[. ]\d{3})+|\d{5,}", label)]
        if len(numbers) == 2:
            ok = numbers[0] <= salary <= numbers[1]
        elif len(numbers) == 1 and any(x in label for x in ("menor", "inferior", "menos de")):
            ok = salary < numbers[0]
        elif len(numbers) == 1 and any(x in label for x in ("o más", "o mas", "superior", "desde")):
            ok = salary >= numbers[0]
        else:
            ok = False
        code = str(item.get("codigo") or "")
        if ok and re.fullmatch(r"S(0[1-9]|1[0-4])",code):
            matches.append(code)
    return matches[0] if len(matches)==1 else None
