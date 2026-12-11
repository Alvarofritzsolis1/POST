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

# Explicit requirements only. No personal data or private notes are copied into the advert.
_TRADE_TERMS = ("albanil","carpinter","pintur","pintor","gasfit","gafit","electric","ceramic","enfierr","fierr","hormigon","moldaj","encofr","tabiqu","yeso","yeser","estuc","techumbr","techero","impermeabil","soldad","estructuras metalicas","ventana","puerta","pisos","climatiz","excavac","movimiento de tierra","paviment","jardiner","paisaj","terminacion")
def manual_trade(specialty,title=""):
    s=normalize(specialty)
    t=normalize(title)
    if any(word in t.split() for word in ("jefe","gerente","supervisor","capataz","residente","director","encargado")):
        return False
    return any(term in s for term in _TRADE_TERMS)

def managerial_level(value):
    return any(word in normalize(value) for word in ("ejecutivo","gerente","directivo","direccion","jefatura","supervisor","alta gerencia","administrativ","secretari","oficinista","profesional"))

def requirement_conditions(req,on=None):
    """Extract explicit positive conditions, not inferred salary or invented start."""
    import re
    on=on or chile_today()
    text=(req.description or "")[:4000]
    title=normalize(req.title or "")
    result={}
    # Split clauses and exclude negated/conditional statements conservatively.
    clauses=[normalize(c) for c in re.split(r";|[\n!?]|\.(?=\s|$)",text) if c.strip()]
    positive=[c for c in clauses if not re.search(r"\b(no|excepto|quizas|posible|opcional|a confirmar|por confirmar|por definir|no confirmado)\b",c)]
    if not req.start_date_pending:
        result["start"]=req.start_date.isoformat()
        result["start_source"]="solicitud"
    else:
        dates=set()
        immediate=False
        for clause in positive:
            if re.search(r"\b(?:inicio|incorporacion|comenzar|ingreso|entrada)\b",clause):
                for match in re.finditer(r"\b(?:inicio|incorporacion|ingreso|entrada|comenzar)(?:\s+(?:el|desde|para|previsto|estimado|de))*\s*[:=]?\s*(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b",clause):
                    try: dates.add(date(int(match[3]),int(match[2]),int(match[1])))
                    except ValueError: pass
                for match in re.finditer(r"\b(?:inicio|incorporacion|ingreso|entrada|comenzar)(?:\s+(?:el|desde|para|previsto|estimado|de))*\s*[:=]?\s*(\d{4})-(\d{2})-(\d{2})\b",clause):
                    try: dates.add(date(int(match[1]),int(match[2]),int(match[3])))
                    except ValueError: pass
            if re.search(r"\b(?:incorporacion|inicio|ingreso|disponibilidad)\s+(?:inmediat[ao]|hoy|a partir de hoy)\b",clause):
                immediate=True
        if len(dates)==1 and not immediate:
            result["start"]=next(iter(dates)).isoformat()
            result["start_source"]="texto de solicitud"
        elif immediate and not dates:
            result["start"]=on.isoformat()
            result["start_source"]="incorporación inmediata solicitada"
    experiences=set()
    salaries=set()
    contracts=set()
    # Explicit non-requirement is valid; don't equate unspecified with zero.
    for clause in clauses:
        if re.search(r"\b(?:sin experiencia|no se requiere experiencia|no requiere experiencia)\b",clause) and not re.search(r"\b(?:pero|aunque|preferible|deseable|excepto)\b",clause):
            experiences.add(0)
    for clause in positive:
        if re.search(r"\b(?:entre|hasta|deseable|idealmente|preferible)\b|\d\s*(?:[-–]|a|o)\s*\d",clause):
            continue
        for m in re.finditer(r"\b(\d{1,2})\s*anos?\s+(?:de\s+)?experiencia\b|\bexperiencia\s*(?:minima|requerida|de)?\s*[:=]?\s*(\d{1,2})\s*anos?\b",clause):
            v=int(m[1] or m[2])
            if v<=80: experiences.add(v)
        # Only clearly stated monthly gross pay, never amounts for subcontracted work.
        if re.search(r"\b(?:sueldo|remuneracion)\s+brut[ao]\s+mensual\b",clause) and not re.search(r"\b(?:entre|hasta|desde|aproximado|liquido)\b",clause):
            for m in re.finditer(r"\b(?:sueldo|remuneracion)\s+brut[ao]\s+mensual\s*[:=]?\s*\$?\s*([0-9]{1,3}(?:[. ][0-9]{3}){1,2}|[0-9]{5,9})\b",clause):
                v=int(m[1].replace(" ","").replace(".",""))
                if 0<v<=100000000: salaries.add(v)
        for kind,pattern in (("obra",r"\bcontrato\s+por\s+(?:obra(?:\s+o\s+faena)?|faena)\b"),("fijo",r"\bcontrato\s+(?:a\s+)?plazo\s+fijo\b"),("indefinido",r"\bcontrato\s+indefinido\b")):
            if re.search(pattern,clause): contracts.add(kind)
        if len(contracts)==1 and re.search(r"\b(?:o|alternativamente)\s+(?:contrato\s+)?(?:indefinido|plazo fijo|por obra)\b",clause):
            contracts.add("ambiguous")
    if len(experiences)==1: result["experience"]=next(iter(experiences))
    if len(salaries)==1: result["salary"]=next(iter(salaries))
    if len(contracts)==1: result["contract_kind"]=next(iter(contracts))
    result["manual_trade"]=manual_trade(req.specialty,title)
    return result
