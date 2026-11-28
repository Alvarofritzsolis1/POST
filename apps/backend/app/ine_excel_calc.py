"""Conservative same-row Excel arithmetic, no eval or guessed formulas."""
import ast
import math
import re

FIELDS = ("cct", "cesp", "ind", "th", "tm")

def calculate(formula, row_number, values, total=None):
    if not isinstance(formula, str) or not formula.startswith("=") or len(formula) > 256:
        return None
    expr = formula[1:].upper().replace("$", "").replace(" ", "")
    if expr.startswith("IFERROR("):
        match = re.fullmatch(r'IFERROR\((.*)[,;](?:0|"")\)', expr)
        if not match:
            return None
        expr = match.group(1)
    def expand(match):
        start, end = match.groups()
        if start > end:
            return "UNSUPPORTED_RANGE"
        return "(" + "+".join(chr(c)+str(row_number) for c in range(ord(start),ord(end)+1)) + ")"
    expr = re.sub(r"SUM\(([D-I])"+str(row_number)+r":([D-I])"+str(row_number)+r"\)", expand, expr)
    expr = re.sub(r"SUM\(([D-I]\d+(?:[,;][D-I]\d+)*)\)", lambda m:"("+re.sub(r"[,;]","+",m.group(1))+")",expr)
    refs = {chr(68+i)+str(row_number):values.get(field) for i,field in enumerate(FIELDS)}
    refs["I"+str(row_number)] = total
    def visit(node):
        if isinstance(node,ast.Name) and refs.get(node.id) is not None:
            return refs[node.id]
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            return node.value
        if isinstance(node,ast.BinOp) and type(node.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div):
            a,b=visit(node.left),visit(node.right)
            if isinstance(node.op,ast.Add): return a+b
            if isinstance(node.op,ast.Sub): return a-b
            if isinstance(node.op,ast.Mult): return a*b
            return a/b
        raise ValueError("unsupported or absent")
    try:
        value=visit(ast.parse(expr,mode="eval").body)
        return value if math.isfinite(value) and value>=0 else None
    except (ValueError,SyntaxError,TypeError,ArithmeticError,RecursionError):
        return None

def ratio_basis(formula, row_number, values, total=None):
    """Only recognize F(row) divided by a sum of distinct current-row cells.
    A shared base supports a weighted analytical ratio, not an official sheet total."""
    if not isinstance(formula, str):
        return None, None
    expr = formula.upper().replace("$", "").replace(" ", "")
    match = re.fullmatch(r'=IFERROR\((.*)[,;](?:0|"")\)', expr)
    if match:
        expr = "=" + match.group(1)
    prefix = "=F" + str(row_number) + "/"
    if not expr.startswith(prefix):
        return None, None
    denom = expr[len(prefix):]
    if denom.startswith("(") and denom.endswith(")"):
        denom = denom[1:-1]
    elif "+" in denom:
        return None, None
    parts = denom.split("+")
    allowed = {c + str(row_number) for c in "DEFGHI"}
    if not parts or len(set(parts)) != len(parts) or not set(parts) <= allowed:
        return None, None
    # I may depend on different formulas across works; never infer a common base from it.
    if "I" + str(row_number) in parts:
        return None, None
    d = calculate("=" + denom, row_number, values, total)
    if d is None or d <= 0:
        return None, None
    return "+".join(sorted(p[0] for p in parts)), d


def derived_value(formula, row_number, values, original_values, cached, total=None, original_total=None):
    """Use original numeric cache only when every source input is unchanged."""
    unchanged = all(values.get(k) == original_values.get(k) for k in FIELDS)
    numeric_cache = type(cached) in (int, float) and math.isfinite(cached)
    if not any(v is not None for v in values.values()):
        return None, "Sin datos"
    if unchanged and numeric_cache:
        return cached, "Original Excel"
    if not formula:
        return None, "Sin fórmula"
    # If original cached values and evaluated source disagree, don't certify recalculation.
    original_eval = calculate(formula, row_number, original_values, original_total)
    if numeric_cache and original_eval is not None and not math.isclose(original_eval, cached, rel_tol=1e-9, abs_tol=1e-9):
        return None, "Fórmula no conciliada"
    result = calculate(formula, row_number, values, total)
    return result, "Recalculado" if result is not None else "No calculable"
