"""Identidad de catálogo: equivalencias explícitas, sin coincidencia difusa.

Las etiquetas históricas quedan disponibles para trazabilidad, no para emitir ni
heredar fichas químicas. Las denominaciones de actividades ambiguas no se fusionan.
"""
import re
import unicodedata

SOURCE_ONLY = frozenset({"HOJALATERIA (ALIAS)", "PAISAJISMO (REVISAR HDS)"})
ALIASES = {
    "ELETRICO": "ELECTRICO", "GASFITERIA": "GASFITER", "GASFINTERIA": "GASFITER",
    "ALBANILERIA": "ALBANIL", "MAESTRO ALBANIL": "ALBANIL",
    "PINTURA": "PINTOR", "PINTURAS": "PINTOR", "MAESTRO PINTOR": "PINTOR",
    "CARPINTERIA": "CARPINTERO", "CARPINTERIA OBRA GRUESA": "CARPINTERO",
    "CARPINTERO DE TERMINACIONES": "CARPINTERIA EN TERMINACIONES",
    "TECHUMBRE": "TECHADOR", "TECHUMBRES": "TECHADOR",
    "ALUMINIO": "ALUMINERO", "ALUMINERIA": "ALUMINERO",
    "CERAMICA": "CERAMISTA", "CERAMICAS": "CERAMISTA",
    "IMPERMEABILIZACION": "IMPERMEABILIZADOR",
    "ENFIERRADURA": "ENFIERRADOR", "ENFIERRADO": "ENFIERRADOR",
    "MOLDAJE": "MOLDAJERO", "MOLDAJES": "MOLDAJERO",
    "HORMIGONADO": "OPERARIO DE HORMIGON", "HORMIGON": "OPERARIO DE HORMIGON",
    "URBANIZACION": "OPERARIO DE URBANIZACION",
    "ESTRUCTURAS METALICAS": "ESTRUCTURERO METALICO",
    "HOJALATERIA": "HOJALATERO", "PAISAJISMO": "PAISAJISTA",
    "CAMARERO DE REDES SANITARIAS": "CAMARERO",
    "INSTALADOR DE PANDERETAS Y VIBRADOS": "INSTALADOR DE PANDERETAS / VIBRADOS",
}
def role_key(cargo: str | None) -> str:
    text = unicodedata.normalize("NFD", (cargo or "").strip().upper())
    raw = re.sub(r"\s+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn"))
    raw = re.sub(r"\s*/\s*", " / ", raw)
    return ALIASES.get(raw, raw)
