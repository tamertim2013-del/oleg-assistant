from __future__ import annotations

import ast
import hashlib
from typing import Any

from .coding_workspace import CodingWorkspace


class CodeIntelligence:
    """Lightweight offline symbol index and Python diagnostics."""

    def __init__(self, workspace: CodingWorkspace) -> None:
        self.workspace = workspace

    def analyze_python(self, relative_path: str) -> dict[str, Any]:
        path = self.workspace.resolve(relative_path)
        if path.suffix.lower() != ".py" or not path.is_file():
            raise ValueError("Expected a Python source file inside the workspace")
        source = self.workspace.read_file(relative_path)["content"]
        try:
            tree = ast.parse(source, filename=relative_path)
        except SyntaxError as exc:
            return {"ok": False, "path": relative_path, "diagnostics": [{
                "kind": "syntax", "line": exc.lineno, "column": exc.offset,
                "message": exc.msg,
            }], "symbols": []}
        symbols: list[dict[str, Any]] = []
        imports: list[str] = []
        diagnostics: list[dict[str, Any]] = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                symbol = {
                    "name": node.name, "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                    "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno),
                    "decorators": [ast.unparse(x) for x in node.decorator_list],
                    "docstring": ast.get_docstring(node),
                }
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbol["parameters"] = [
                        {"name": arg.arg, "annotation": ast.unparse(arg.annotation) if arg.annotation else None}
                        for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
                    ]
                    symbol["returns_annotation"] = (
                        ast.unparse(node.returns) if node.returns else None
                    )
                    symbol["is_async"] = isinstance(node, ast.AsyncFunctionDef)
                symbols.append(symbol)
            elif isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append("." * node.level + (node.module or ""))
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id.startswith("TODO_"):

                    diagnostics.append({"kind": "todo_marker", "line": node.lineno,
                                        "message": f"Unresolved marker {node.id}"})
        return {
            "ok": True, "path": relative_path, "sha256": hashlib.sha256(source.encode()).hexdigest(),
            "symbols": sorted(symbols, key=lambda item: (item["line"], item["name"])),
            "imports": sorted(set(imports)), "diagnostics": diagnostics,
        }

    def index(self, relative_path: str = ".", *, limit: int = 2000) -> dict[str, Any]:
        listing = self.workspace.list_files(relative_path, limit=min(max(limit, 1), 2000))
        symbols: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        for item in listing["files"]:
            if not item.endswith(".py"):
                continue
            try:
                result = self.analyze_python(item)
                symbols.extend({**symbol, "path": item} for symbol in result["symbols"])
                if not result["ok"]:
                    errors.extend({"path": item, **diag} for diag in result["diagnostics"])
            except (OSError, ValueError) as exc:
                errors.append({"path": item, "message": str(exc)})
        return {"symbols": symbols, "diagnostics": errors, "truncated": listing["truncated"]}

    def find_references(self, symbol: str, relative_path: str = ".", *, limit: int = 200) -> dict[str, Any]:
        if not symbol.isidentifier():
            raise ValueError("Symbol must be a valid identifier")
        result = self.workspace.search_text(symbol, relative_path, limit=min(max(limit, 1), 200))
        matches = []
        for item in result["matches"]:
            if item["text"].strip().startswith("#"):
                continue
            matches.append(item)
        return {"symbol": symbol, "references": matches, "truncated": result["truncated"]}
