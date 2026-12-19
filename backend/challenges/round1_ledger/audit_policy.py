"""Static AST & defensive contract audit check for Round 1 (CWE-89 remediation)."""

from __future__ import annotations

import ast
import json
import pathlib
import sys


def _contains_dynamic_string_building(node: ast.AST) -> bool:
    """Detect f-strings, +/% concatenation, or .format() inside an AST expression."""
    for child in ast.walk(node):
        if isinstance(child, ast.JoinedStr):
            return True
        if isinstance(child, ast.BinOp) and isinstance(child.op, (ast.Add, ast.Mod)):
            return True
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Attribute)
            and child.func.attr == "format"
        ):
            return True
    return False


def audit_file(path: pathlib.Path) -> dict[str, object]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))

    assignments: dict[str, list[ast.AST]] = {}
    violations: list[str] = []
    parameterized_calls = 0

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments.setdefault(target.id, []).append(node.value)

    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "execute"
            and node.args
        ):
            sql_arg = node.args[0]
            # Check inline dynamic string building
            if _contains_dynamic_string_building(sql_arg):
                violations.append(
                    f"Line {node.lineno}: cursor.execute() uses dynamic string interpolation instead of '?' placeholders."
                )
                continue

            # Check variable-assigned SQL strings across all branches
            if isinstance(sql_arg, ast.Name) and sql_arg.id in assignments:
                assigned_exprs = assignments[sql_arg.id]
                if any(_contains_dynamic_string_building(expr) for expr in assigned_exprs):
                    violations.append(
                        f"Line {node.lineno}: SQL variable '{sql_arg.id}' is built via string formatting/concatenation (CWE-89)."
                    )
                    continue

            # Check that SELECT queries with WHERE clauses pass bound parameters
            sql_text = ast.unparse(sql_arg)
            if isinstance(sql_arg, ast.Name) and sql_arg.id in assignments:
                sql_text = " ".join(ast.unparse(expr) for expr in assignments[sql_arg.id])

            if "WHERE" in sql_text.upper():
                if len(node.args) < 2:
                    violations.append(
                        f"Line {node.lineno}: WHERE query in cursor.execute() is missing bound parameter tuple/list."
                    )
                else:
                    parameterized_calls += 1

    # Also verify benign apostrophe handling works cleanly (standard QA check for parameterized queries)
    if not violations:
        sys.path.insert(0, str(path.parent))
        from service import LedgerRepository  # type: ignore

        repo = LedgerRepository()
        cur = repo.conn.cursor()
        cur.execute(
            "INSERT INTO ledger_entries (owner, category, amount_cents, memo) VALUES (?, ?, ?, ?)",
            ("O'Connor", "cloud", 1200, "Safe name handling check"),
        )
        repo.conn.commit()
        rows = repo.search_entries("O'Connor")
        if len(rows) != 1 or repo.get_total_cents("O'Connor") != 1200:
            violations.append("Parameterized lookup failed benign apostrophe owner record ('O\\'Connor').")

    passed = len(violations) == 0 and parameterized_calls >= 2
    if not violations and parameterized_calls < 2:
        violations.append("Expected at least 2 parameterized WHERE execute() calls.")

    return {
        "passed": passed,
        "cwe": "CWE-89",
        "parameterized_calls": parameterized_calls,
        "violations": violations,
    }


if __name__ == "__main__":
    target = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).with_name("service.py")
    result = audit_file(target)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["passed"] else 1)
