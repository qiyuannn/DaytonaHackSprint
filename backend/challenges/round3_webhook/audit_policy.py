"""Static AST & policy verifier for Round 3 (CWE-798, CWE-208, CWE-770 remediation)."""

from __future__ import annotations

import ast
import hashlib
import hmac
import json
import os
import pathlib
import sys


def audit_file(path: pathlib.Path) -> dict[str, object]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    violations: list[str] = []

    # 1. Check CWE-798: No string literal assigned to *SECRET* variable or fallback default
    reads_env = False
    uses_compare_digest = False

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and "SECRET" in target.id.upper():
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                        violations.append(
                            f"Line {node.lineno}: Hardcoded string constant assigned to '{target.id}' (CWE-798)."
                        )
        if isinstance(node, ast.Call):
            unparsed_func = ast.unparse(node.func)
            if unparsed_func in {"os.getenv", "os.environ.get"}:
                reads_env = True
                if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and node.args[1].value:
                    violations.append(
                        f"Line {node.lineno}: Environment secret lookup still supplies a hardcoded fallback secret (CWE-798)."
                    )
            if unparsed_func == "hmac.compare_digest":
                uses_compare_digest = True
        if isinstance(node, ast.Subscript) and "os.environ" in ast.unparse(node.value):
            reads_env = True

    if not reads_env:
        violations.append("AST check: Signing secret is not loaded from os.environ / os.getenv (CWE-798).")
    if not uses_compare_digest:
        violations.append("AST check: Missing constant-time hmac.compare_digest() verification (CWE-208).")

    # 2. Check CWE-770: Oversized batch (>100 items) is rejected with ValueError
    sys.path.insert(0, str(path.parent))
    os.environ["WEBHOOK_SECRET"] = "policy-verify-key"
    from service import verify_and_mint_credits  # type: ignore

    oversized_payload = json.dumps(
        {"items": [{"attendee": f"user_{i}@example.com", "credits": 1} for i in range(250)]}
    ).encode("utf-8")
    sig = hmac.new(b"policy-verify-key", oversized_payload, hashlib.sha256).hexdigest()

    try:
        verify_and_mint_credits(oversized_payload, sig)
        violations.append(
            "Policy check: Unbounded batch of 250 items was accepted without an upper cap (CWE-770; expected ValueError)."
        )
    except ValueError:
        pass
    except Exception as exc:
        violations.append(f"Policy check: Expected ValueError on oversized batch, got {type(exc).__name__}.")

    return {
        "passed": len(violations) == 0,
        "cwe": "CWE-798 / CWE-208 / CWE-770",
        "violations": violations,
    }


if __name__ == "__main__":
    target = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).with_name("service.py")
    result = audit_file(target)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["passed"] else 1)
