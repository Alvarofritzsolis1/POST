"""Compile only the bounded formula grammar observed in provisional induction.

Compilation is an offline migration operation. Runtime evaluates the resulting
JSON-compatible tree against flat, already-normalized documentary fields;
there is no workbook, general spreadsheet evaluator, external lookup or eval.
Unsupported syntax or incomplete date input fails closed. This is not a proof
of visual or legal fidelity and the provisional source is not approved.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date
import re


class InductionFormulaError(ValueError):
    """An unsupported formula/tree or invalid data; messages exclude values."""


# Map only the 14 source coordinates actually used by the induction grammar.
INDUCTION_FIELDS = {
    "C5": "employer.name", "C6": "employer.rut",
    "C7": "extra.representative_name", "C8": "extra.representative_rut",
    "C9": "extra.employer_phone", "C10": "extra.employer_address",
    "C13": "extra.employer_email", "C14": "extra.specialty",
    "C17": "worker.name", "C18": "worker.rut", "C29": "role",
    "C30": "extra.site_address", "D30": "site.name", "C40": "event.date",
}
_FIELDS = frozenset(INDUCTION_FIELDS.values())
_ARITY = {"RIGHT": 2, "DAY": 1, "MONTH": 1, "YEAR": 1, "CHAR": 1, "REPT": 2}
_MAX_FORMULA = 16_384
_MAX_DEPTH = 16
_MAX_NODES = 200
_MAX_INT = 32_767
_MAX_OUTPUT = 32_767
_TOKEN = re.compile(
    r'''(?P<space>\s+)|(?P<text>"(?:[^"]|"")*")|'''
    r"""(?P<ref>'Datos Contrato'!\$?[A-Z]{1,3}\$?[1-9][0-9]{0,5})|"""
    r"(?P<int>[0-9]+)|(?P<name>[A-Z][A-Z0-9_]*)|(?P<punct>[&(),])",
    re.IGNORECASE,
)
_BAD_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _text(value):
    if not isinstance(value, str) or _BAD_TEXT.search(value) or len(value) > _MAX_OUTPUT:
        raise InductionFormulaError("Texto de fórmula inválido o demasiado extenso.")
    if len(value.encode("utf-16-le")) // 2 > _MAX_OUTPUT:
        raise InductionFormulaError("El resultado de fórmula excede el límite de celda.")
    return value


def _integer(value):
    if type(value) is not int or not 0 <= value <= _MAX_INT:
        raise InductionFormulaError("Entero de fórmula fuera del rango permitido.")
    return value


def _tokens(formula):
    if not isinstance(formula, str) or not formula.startswith("=") or len(formula) > _MAX_FORMULA:
        raise InductionFormulaError("Fórmula inválida o demasiado extensa.")
    tokens = []
    offset = 1
    while offset < len(formula):
        match = _TOKEN.match(formula, offset)
        if not match:
            raise InductionFormulaError("Sintaxis de fórmula no admitida.")
        offset = match.end()
        if match.lastgroup != "space":
            tokens.append((match.lastgroup, match.group()))
            if len(tokens) > 4 * _MAX_NODES:
                raise InductionFormulaError("Demasiados elementos en la fórmula.")
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens, self.i, self.nodes = tokens, 0, 0

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else (None, None)

    def accept(self, punct):
        if self.peek() == ("punct", punct):
            self.i += 1
            return True
        return False

    def expect(self, punct):
        if not self.accept(punct):
            raise InductionFormulaError("Estructura de fórmula no admitida.")

    def node(self, result, depth):
        self.nodes += 1
        if self.nodes > _MAX_NODES or depth > _MAX_DEPTH:
            raise InductionFormulaError("La fórmula supera los límites de complejidad.")
        return result

    def expr(self, depth=0):
        nodes = [self.atom(depth + 1)]
        while self.accept("&"):
            nodes.append(self.atom(depth + 1))
        return nodes[0] if len(nodes) == 1 else self.node(["concat", nodes], depth)

    def atom(self, depth):
        if depth > _MAX_DEPTH:
            raise InductionFormulaError("La fórmula supera los límites de profundidad.")
        kind, value = self.peek()
        self.i += 1
        if kind == "text":
            return self.node(["text", _text(value[1:-1].replace('""', '"'))], depth)
        if kind == "int":
            if len(value) > 5:
                raise InductionFormulaError("Entero de fórmula fuera del rango permitido.")
            return self.node(["int", _integer(int(value))], depth)
        if kind == "ref":
            coord = value.split("!", 1)[1].replace("$", "").upper()
            if coord not in INDUCTION_FIELDS:
                raise InductionFormulaError("Campo de origen fuera del catálogo de inducción.")
            return self.node(["field", INDUCTION_FIELDS[coord]], depth)
        if kind == "name" and value.upper() in _ARITY:
            name = value.upper()
            self.expect("(")
            args = [self.expr(depth + 1)]
            while self.accept(","):
                args.append(self.expr(depth + 1))
            self.expect(")")
            if len(args) != _ARITY[name]:
                raise InductionFormulaError("Cantidad de argumentos no admitida.")
            _validate_call(name, args)
            return self.node(["call", name, args], depth)
        raise InductionFormulaError("Operando o función no admitidos.")


def _validate_call(name, args):
    # This subset intentionally excludes arbitrary date serial arithmetic,
    # dynamic substring lengths, dynamic repeat counts and control characters.
    if name in {"DAY", "MONTH", "YEAR"} and args != [["field", "event.date"]]:
        raise InductionFormulaError("La fecha debe proceder del campo documental permitido.")
    if name in {"RIGHT", "REPT"} and (not isinstance(args[1], list) or len(args[1]) != 2 or args[1][0] != "int"):
        raise InductionFormulaError("La cantidad debe ser un entero literal.")
    if name == "CHAR" and args != [["int", 10]]:
        raise InductionFormulaError("Solo se admite CHAR(10) como salto de línea.")


def compile_formula(formula: str) -> list:
    """Return a portable native expression tree, with no Excel references."""
    parser = _Parser(_tokens(formula))
    tree = parser.expr()
    if parser.i != len(parser.tokens):
        raise InductionFormulaError("Contenido adicional no admitido en la fórmula.")
    return tree


def evaluate_formula(tree: list, fields: Mapping[str, str]) -> str:
    """Evaluate one native tree against explicit strings (normalized RUT/ISO dates).

    Blank non-date fields stay blank in an unissued draft. An absent or invalid
    event date fails closed rather than generating a fictitious historical date.
    Tree validation is repeated because persisted JSON is a trust boundary.
    """
    if not isinstance(fields, Mapping):
        raise InductionFormulaError("Se requieren datos documentales normalizados.")
    count = 0

    def visit(node, depth=0):
        nonlocal count
        count += 1
        if count > _MAX_NODES or depth > _MAX_DEPTH or not isinstance(node, list) or not node:
            raise InductionFormulaError("Expresión nativa inválida o demasiado compleja.")
        tag = node[0]
        if tag == "text" and len(node) == 2:
            return _text(node[1])
        if tag == "int" and len(node) == 2:
            return _integer(node[1])
        if tag == "field" and len(node) == 2 and isinstance(node[1], str) and node[1] in _FIELDS:
            return _text(fields.get(node[1], ""))
        if tag == "concat" and len(node) == 2 and isinstance(node[1], list) and 2 <= len(node[1]) <= _MAX_NODES:
            parts, total = [], 0
            for child in node[1]:
                part = as_text(visit(child, depth + 1))
                total += len(part.encode("utf-16-le")) // 2
                if total > _MAX_OUTPUT:
                    raise InductionFormulaError("El resultado de fórmula excede el límite de celda.")
                parts.append(part)
            return "".join(parts)
        if tag == "call" and len(node) == 3 and isinstance(node[1], str) and node[1] in _ARITY:
            name, args = node[1], node[2]
            if not isinstance(args, list) or len(args) != _ARITY[name]:
                raise InductionFormulaError("Cantidad de argumentos no admitida.")
            _validate_call(name, args)
            values = [visit(arg, depth + 1) for arg in args]
            if name in {"DAY", "MONTH", "YEAR"}:
                value = values[0]
                if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise InductionFormulaError("La fecha documental debe ser válida (AAAA-MM-DD).")
                try:
                    day = date.fromisoformat(value)
                except ValueError:
                    raise InductionFormulaError("La fecha documental debe ser válida (AAAA-MM-DD).") from None
                return {"DAY": day.day, "MONTH": day.month, "YEAR": day.year}[name]
            if name == "CHAR":
                return "\n"
            text, n = as_text(values[0]), _integer(values[1])
            if name == "RIGHT":
                return text[-n:] if n else ""
            if len(text.encode("utf-16-le")) // 2 * n > _MAX_OUTPUT:
                raise InductionFormulaError("El resultado de fórmula excede el límite de celda.")
            return text * n
        raise InductionFormulaError("Nodo de expresión nativa no admitido.")

    def as_text(value):
        return _text(str(value) if type(value) is int else value)

    return as_text(visit(tree))
