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
