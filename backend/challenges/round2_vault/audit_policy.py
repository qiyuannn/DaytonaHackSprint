"""Static AST & authorization policy verifier for Round 2 (CWE-862 remediation)."""

from __future__ import annotations

import ast
import json
import pathlib
import sys


def audit_file(path: pathlib.Path) -> dict[str, object]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    violations: list[str] = []

    # 1. Static AST check: ensure PermissionError is referenced in authorization guard logic
    if "PermissionError" not in source:
        violations.append("AST check: Missing explicit PermissionError authorization guard in VaultService.")

    method_names = {"get_vault_summary", "update_daily_limit"}
    found_methods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in method_names:
            found_methods.add(node.name)
            body_text = ast.unparse(node)
            if "requester_id" not in body_text or ("owner_id" not in body_text and "_authorize" not in body_text and "_check" not in body_text):
                violations.append(
                    f"Line {node.lineno}: Method '{node.name}' does not verify requester_id against vault owner_id (CWE-862)."
                )

    # 2. Defensive access-control contract check using standard non-owner member identity
    sys.path.insert(0, str(path.parent))
    from service import VaultService  # type: ignore

    svc = VaultService()
    try:
        svc.get_vault_summary("u_bob", "member", "vault_101")
        violations.append("Policy check: Non-owner member 'u_bob' was allowed to read 'vault_101' (expected PermissionError).")
    except PermissionError:
        pass
    except Exception as exc:
        violations.append(f"Policy check: Expected PermissionError on cross-tenant read, got {type(exc).__name__}.")

    try:
        svc.update_daily_limit("u_bob", "member", "vault_101", 500)
        violations.append("Policy check: Non-owner member 'u_bob' was allowed to update 'vault_101' (expected PermissionError).")
    except PermissionError:
        pass
    except Exception as exc:
        violations.append(f"Policy check: Expected PermissionError on cross-tenant update, got {type(exc).__name__}.")

    return {
        "passed": len(violations) == 0,
        "cwe": "CWE-862",
        "checked_methods": sorted(found_methods),
        "violations": violations,
    }


if __name__ == "__main__":
    target = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).with_name("service.py")
    result = audit_file(target)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["passed"] else 1)
