"""Verified payroll defaults; no invented catalog ranges."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import unicodedata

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

def normalize(value):
    return " ".join("".join(c for c in unicodedata.normalize("NFD",str(value or "").casefold()) if not unicodedata.combining(c)).split())

def amounts(label):
    # A period may be a thousands separator; bounded linear tokenization.
    result=[]
    token=""
    for c in label[:256]+" ":
        if c in "0123456789.":
            token+=c
        elif token:
            digits=token.replace(".","")
            if 5<=len(digits)<=10 and digits.isascii() and digits.isdigit():
                result.append(int(digits))
            token=""
    return result

def salary_code(options, salary):
    matches=[]
    allowed={f"S{i:02}" for i in range(1,15)}
    for item in options:
        label=normalize(item.get("nombre"))
        n=amounts(label)
        if len(n)==2:
            ok=n[0]<=salary<=n[1]
        elif len(n)==1 and any(x in label for x in ("menor","inferior","menos de")):
            ok=salary<n[0]
        elif len(n)==1 and any(x in label for x in ("o mas","superior","desde")):
            ok=salary>=n[0]
        else:
            ok=False
        code=item.get("codigo")
        if ok and code in allowed:
            matches.append(code)
    return matches[0] if len(matches)==1 else None

def has_contact(value):
    # Reject common contact markers; upstream BNE also analyses text.
    s=value.casefold()
    if any(mark in s for mark in ("@","https:","http:","www.","wa.me","whatsapp")):
        return True
    digits=""
    for c in s+" ":
        if c in "0123456789":
            digits+=c
            if len(digits)>=9:
                return True
        elif c not in " +-().":
            digits=""
    return False
