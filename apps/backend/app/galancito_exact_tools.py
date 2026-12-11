"""Strict, pure, local arithmetic for explicitly supplied hypothetical values.

No eval, database access, tool execution or inference. Unknown wording declines
rather than assuming facts about GALANT or an actual worksite.
"""
import re
from fractions import Fraction
from .galancito_triage import plain

_PROPORTIONAL = re.compile(
    r"(?:una obra|un trabajo) necesita ([1-9][0-9]{0,3}) trabajadores durante "
    r"([1-9][0-9]{0,3}) dias si trabajan ([1-9][0-9]{0,3}) "
    r"(?:personas|trabajadores) al mismo rendimiento cuantos dias necesitan"
    r"(?: explica brevemente y entrega el resultado)?"
)

def proportional_days(message: str) -> str | None:
    match = _PROPORTIONAL.fullmatch(plain(message))
    if match is None:
        return None
    workers, days, new_workers = map(int, match.groups())
    result = Fraction(workers * days, new_workers)
    exact = str(result.numerator) if result.denominator == 1 else f"{result.numerator}/{result.denominator}"
    return (f"Si el trabajo total y el rendimiento por persona se mantienen constantes, "
            f"el cálculo es {workers} × {days} ÷ {new_workers} = {exact}. "
            f"Resultado: {exact} días de trabajo. No es un plazo verificado de GALANT.")
