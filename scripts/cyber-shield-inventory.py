#!/usr/bin/env python3
"""Inventory tracked files and FastAPI decorator candidates; not an audit pass."""
import ast
import json
import subprocess
from pathlib import Path
root = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], text=True).strip())
paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
result = {"files": [], "routes": [], "parse_errors": []}
for name in filter(None, paths):
    path = root / name
    result["files"].append({"path": name, "reviewed": False})
    if not name.startswith("apps/backend/app/") or not name.endswith(".py"):
        continue
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeError):
        result["parse_errors"].append(name)
        continue
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for d in node.decorator_list:
            if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in {
                "get", "post", "put", "patch", "delete", "head", "options", "api_route", "websocket"
            }:
                result["routes"].append({"path": name, "line": node.lineno,
                    "handler": node.name, "method": d.func.attr,
                    "route_expression": ast.unparse(d.args[0]) if d.args else None,
                    "authorization_verified": False})
result["note"] = "Static inventory only; dynamic registrations and router prefixes require runtime reconciliation."
print(json.dumps(result, ensure_ascii=False, indent=2))
