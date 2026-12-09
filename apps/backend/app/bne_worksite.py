"""Resolve confirmed worksite geography and save reusable labels, never cross-environment IDs."""
from pathlib import Path
from .bne_defaults import normalize
from .galancito_communes import find_communes

# Existing SUBDERE CUT_2018_v04 list, ordered by region; check boundaries rather than assuming BNE IDs.
_REGIONS = [
    ("Iquique","Tarapacá",7),("Antofagasta","Antofagasta",9),("Copiapó","Atacama",9),
    ("La Serena","Coquimbo",15),("Valparaíso","Valparaíso",38),("Rancagua","Libertador General Bernardo O'Higgins",33),
    ("Talca","Maule",30),("Concepción","Biobío",33),("Temuco","La Araucanía",32),
    ("Puerto Montt","Los Lagos",30),("Coyhaique","Aysén del General Carlos Ibáñez del Campo",10),
    ("Punta Arenas","Magallanes y de la Antártica Chilena",11),("Santiago","Metropolitana de Santiago",52),
    ("Valdivia","Los Ríos",12),("Arica","Arica y Parinacota",4),("Chillán","Ñuble",21),
]
def region_map():
    names=Path(__file__).with_name("comunas_chile.txt").read_text(encoding="utf-8").splitlines()
    pos=0
    result={}
    for first,region,count in _REGIONS:
        group=names[pos:pos+count]
        if len(group)!=count or group[0]!=first:
            return {}
        for name in group:
            result[normalize(name)]=(name,region)
        pos+=count
    return result if pos==len(names)==346 else {}

def location_hint(value):
    if not value:
        return None
    mapping=region_map()
    normalized=normalize(value)
    # A region name alone may also name a commune; do not guess the locality.
    if normalized in {normalize(region) for _,region,_ in _REGIONS}:
        return None
    direct=mapping.get(normalized)
    if direct:
        return {"commune":direct[0],"region":direct[1]}
    matches=find_communes(value)
    # Never choose between multiple municipalities or infer from a private worksite name.
    if len(matches)!=1:
        return None
    match=mapping.get(normalize(matches[0]))
    if not match:
        return None
    # Avoid interpreting a bare region as a municipality (e.g. Región del Maule).
    if normalized.startswith("region"):
        return None
    if normalize(matches[0]) in {normalize(region) for _,region,_ in _REGIONS} and not normalized.startswith("comuna"):
        return None
    return {"commune":match[0],"region":match[1]}
