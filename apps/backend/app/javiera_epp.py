"""Catálogo de equipos de protección personal y cantidades entregadas."""
from __future__ import annotations

import re
import unicodedata

EPP_NAMES = (
    "Casco de Seguridad",
    "Calzado de Seguridad",
    "Lentes de Seguridad",
    "Guantes de Cabritilla",
    "Protección Auditiva/Mascarilla",
    "Arnés de seguridad",
    "Delantal de cuero",
    "Guantes de soldador",
)

EPP_ALIASES = (
    ("casco", "casco de seguridad"),
    ("calzado de seguridad", "zapato de seguridad", "zapatos de seguridad",
     "bota de seguridad", "botas de seguridad", "botín de seguridad",
     "botines de seguridad", "botin de seguridad", "botines de seguridad"),
    ("lentes", "lentes de seguridad", "antiparras de seguridad"),
    ("guantes de cabritilla", "guante de cabritilla"),
    ("protección auditiva/mascarilla", "protección auditiva", "proteccion auditiva",
     "mascarilla", "protector auditivo"),
    ("arnés", "arnés de seguridad", "arnes", "arnes de seguridad"),
    ("delantal de cuero",),
    ("guantes de soldador", "guantes para soldador"),
)

class EppInputError(ValueError):
    """El valor no identifica de forma inequívoca un EPP realmente entregado."""


def normalize_epp(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", str(value).strip().casefold())
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


EPP_LOOKUP: dict[str, int] = {}
for _index, _names in enumerate(EPP_ALIASES):
    for _entry in (*_names, EPP_NAMES[_index]):
        _key = normalize_epp(_entry)
        if _key in EPP_LOOKUP and EPP_LOOKUP[_key] != _index:
            raise RuntimeError("Alias EPP duplicado: " + _key)
        EPP_LOOKUP[_key] = _index

DATE_LIKE = re.compile(r"^(?:\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d{4}[-/]\d{1,2}[-/]\d{1,2})$")


def epp_quantities(raw: str) -> list[int]:
    """Acepta `2 casco; lentes`; rechaza fechas, categorías ambiguas y >30.

    No inventa entregas ni asigna cantidades por defecto fuera de lo
    declarado por el usuario. Todas las cantidades ausentes son cero.
    """
    if not isinstance(raw, str):
        raise EppInputError("Selecciona los EPP realmente entregados.")
    quantities = [0] * len(EPP_NAMES)
    for candidate in re.split(r"[,;\n]", raw):
        value = candidate.strip()
        if not value:
            continue
        if DATE_LIKE.fullmatch(value):
            raise EppInputError(
                f"«{value}» es una fecha, no un EPP. Corrige «Fecha efectiva del evento» "
                "y selecciona debajo el elemento que se entregó."
            )
        match = re.fullmatch(r"(?:(\d{1,2})\s*(?:[x×]\s*)?\s+|(?:(\d{1,2})[x×]\s*))?(.+)", value, re.I)
        if not match:
            raise EppInputError(f"No se reconoce el EPP «{value}».")
        amount = int(match.group(1) or match.group(2) or 1)
        description = normalize_epp(match.group(3))
        if DATE_LIKE.fullmatch(description):
            raise EppInputError(
                f"«{description}» es una fecha, no un EPP. Completa el elemento entregado."
            )
        index = EPP_LOOKUP.get(description)
        if index is None:
            if description in {"guantes", "guante", "proteccion", "seguridad"}:
                raise EppInputError(
                    f"«{value}» es ambiguo. Selecciona el tipo exacto de EPP "
                    "(por ejemplo, Guantes de Cabritilla o Guantes de soldador)."
                )
            raise EppInputError(
                f"EPP no reconocido: «{value}». Usa una de las ocho opciones "
                "disponibles en el formato Excel; no se añadirá ningún elemento ficticio."
            )
        if not 1 <= amount <= 30 or quantities[index] + amount > 30:
            raise EppInputError("La cantidad del EPP «" + EPP_NAMES[index] + "» debe ser de 1 a 30.")
        quantities[index] += amount
    if not sum(quantities):
        raise EppInputError("Selecciona al menos un EPP efectivamente entregado y su cantidad.")
    return quantities



def native_delivery_items(raw: str) -> list[tuple[int, str]]:
    """Keep the actual equipment names and quantities from the delivery."""
    items = []
    for line in re.split(r"[;\n]", raw):
        if not line.strip():
            continue
        match = re.fullmatch(r"([1-9]\d{0,3})(?:\s*[x×]\s*|\s+)(.+)", line.strip(), re.I)
        if not match:
            raise EppInputError("Indica cantidad y equipo en cada entrada. Ejemplo: 1 casco; 2 pares de guantes.")
        name = match.group(2).strip()
        if not re.search(r"[^\W\d_]", name) or normalize_epp(name) in {
            "guantes", "mascarilla", "proteccion auditiva/mascarilla", "proteccion", "epp"
        }:
            raise EppInputError("Identifica el tipo de equipo. Registra por separado la protección respiratoria y la auditiva.")
        items.append((int(match.group(1)), name))
    if not items:
        raise EppInputError("Registra al menos un equipo efectivamente entregado.")
    return items


def epp_catalog() -> list[dict]:
    return [
        {"name": name, "aliases": list(EPP_ALIASES[index]), "max_quantity": 30}
        for index, name in enumerate(EPP_NAMES)
    ]


def paper_equipment(raw: str) -> list[str]:
    """Blank paper boxes and recorded deliveries have disjoint representations."""
    rows = raw.splitlines()
    if not 1 <= len(rows) <= 30:
        raise EppInputError("Incluye entre 1 y 30 equipos.")
    result = []
    seen = set()
    for row in rows:
        name = row.removeprefix("[ ] ").strip()
        key = normalize_epp(name)
        if (not row.startswith("[ ] ") or not re.fullmatch(r"[^\W\d_][\w .,/()+-]{1,79}", name)
                or key in seen or key in {"ninguno", "varios", "epp"}):
            raise EppInputError("Revisa los nombres de los equipos y elimina los repetidos.")
        result.append(name)
        seen.add(key)
    return result


PAPER_OPTIONS = {
    "common": [*EPP_NAMES[:4], "Chaleco reflectante", "Protección auditiva"],
    "welding": ["Máscara de soldar", "Guantes de soldador", "Delantal de cuero", "Polainas de cuero"],
    "height": ["Arnés de seguridad"],
}


def suggested_equipment(role: str) -> str:
    names = PAPER_OPTIONS["common"].copy()
    if re.search(r"\bSOLDAD(OR|ORA|URA)\b", role):
        names.extend(PAPER_OPTIONS["welding"])
    if re.search("ALTURA|TECHUMBRE|ANDAMIO", role):
        names.extend(PAPER_OPTIONS["height"])
    return "\n".join("[ ] " + name for name in names)
