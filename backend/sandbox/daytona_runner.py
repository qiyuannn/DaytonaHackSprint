"""Daytona Sandbox Runner supporting both GitHub repo files and built-in test suites."""

from __future__ import annotations

import ast
import base64
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass

UNIVERSAL_AUDITOR_PATH = pathlib.Path(__file__).resolve().parent.parent / "universal_auditor.py"


@dataclass
class SandboxRunResult:
    pytest_passed: bool
    pytest_output: str
    policy_passed: bool
    policy_violations: list[str]
    constraint_passed: bool
    constraint_note: str
    sandbox_mode: str
    sandbox_id: str
    duration_ms: int


def evaluate_spectator_constraint(
    original_code: str,
    candidate_code: str,
    active_constraint: str,
    filename: str = "service.py",
) -> tuple[bool, str]:
    """Verify structural spectator constraints via AST & line metrics."""
    ext = pathlib.Path(filename).suffix.lower()
    constraint_lower = active_constraint.lower()
    non_empty_lines = [ln for ln in candidate_code.splitlines() if ln.strip()]

    line_cap_match = re.search(r"(?:<=|max|under)\s*(\d+)\s*lines", constraint_lower)
    if line_cap_match:
        cap = int(line_cap_match.group(1))
        actual = len(candidate_code.splitlines())
        if actual > cap:
            return (
                False,
                f"Handicap violated: Patch has {actual} total lines, exceeding cap of {cap} lines.",
            )

    if ext == ".py":
        try:
            orig_tree = ast.parse(original_code)
            cand_tree = ast.parse(candidate_code)
        except SyntaxError as exc:
            return False, f"Candidate patch contains Python SyntaxError: {exc}"

        orig_funcs = {
            node.name: [arg.arg for arg in node.args.args]
            for node in ast.walk(orig_tree)
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
        }
        cand_funcs = {
            node.name: [arg.arg for arg in node.args.args]
            for node in ast.walk(cand_tree)
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
        }
        for fn_name, fn_args in orig_funcs.items():
            if fn_name not in cand_funcs:
                return False, f"Rule violated: Public function/method '{fn_name}' was deleted."
            if cand_funcs[fn_name] != fn_args:
                return (
                    False,
                    f"Rule violated: Signature of '{fn_name}' changed from {fn_args} to {cand_funcs[fn_name]}.",
                )

        # Check strict fail-closed secret rule (forbids os.environ.get("...", "") empty fallback)
        if "fail-closed" in constraint_lower or "empty '' fallback forbidden" in constraint_lower:
            for node in ast.walk(cand_tree):
                if isinstance(node, ast.Call) and ast.unparse(node.func) in {"os.environ.get", "os.getenv"}:
                    if len(node.args) == 1:
                        return (
                            False,
                            "Fail-closed rule violated: os.getenv() returns None when unset instead of raising an error.",
                        )
                    if (
                        len(node.args) >= 2
                        and isinstance(node.args[1], ast.Constant)
                        and node.args[1].value in {"", None}
                    ):
                        return (
                            False,
                            "Fail-closed rule violated: Patch used an empty string '' fallback secret instead of failing closed!",
                        )

    return True, f"Passed handicap check ({len(non_empty_lines)} non-empty LOC, public API preserved)."


def build_github_integrity_test(original_code: str, filename: str) -> str:
    """Generate a Python syntax + AST symbol-preservation verification script for any GitHub file."""
    ext = pathlib.Path(filename).suffix.lower()
    expected_classes: list[str] = []
    expected_funcs: list[str] = []
    if ext == ".py":
        try:
            tree = ast.parse(original_code)
            expected_classes = sorted({n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)})
            expected_funcs = sorted(
                {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and not n.name.startswith("_")}
            )
        except SyntaxError:
            pass

    return f'''"""Auto-generated Daytona syntax & AST structure verification check for {filename}."""
import ast
import pathlib
import py_compile

TARGET = pathlib.Path({filename!r})
EXPECTED_CLASSES = {expected_classes!r}
EXPECTED_FUNCS = {expected_funcs!r}


def test_file_exists_and_non_empty() -> None:
    assert TARGET.exists(), "Target file missing"
    content = TARGET.read_text(encoding="utf-8")
    assert len(content.strip()) > 10, "Patched file is unexpectedly empty"


def test_syntax_and_api_preservation() -> None:
    if TARGET.suffix.lower() == ".py":
        py_compile.compile(str(TARGET), doraise=True)
        tree = ast.parse(TARGET.read_text(encoding="utf-8"))
        classes = {{n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}}
        funcs = {{n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}}
        for cls_name in EXPECTED_CLASSES:
            assert cls_name in classes, f"Class {{cls_name}} was removed by patch"
        for fn_name in EXPECTED_FUNCS:
            assert fn_name in funcs, f"Function {{fn_name}} was removed by patch"
    else:
        text = TARGET.read_text(encoding="utf-8")
        assert text.count("{{") == text.count("}}"), "Unbalanced braces in JS/TS patch"
'''


class DaytonaSandboxRunner:
    """Runs AST security checks and integrity/pytest verification inside Daytona (or local fallback)."""

    def __init__(self) -> None:
        self.api_key = os.getenv("DAYTONA_API_KEY", "").strip()
        self.api_url = os.getenv("DAYTONA_API_URL", "").strip()

    @property
    def status_label(self) -> str:
        self.api_key = os.getenv("DAYTONA_API_KEY", "").strip()
        if self.api_key:
            return "Daytona Cloud SDK Ready"
        return "Local Isolated Sandbox"

    def verify_github_file(
        self,
        *,
        filename: str,
        original_code: str,
        candidate_code: str,
        active_constraint: str,
    ) -> SandboxRunResult:
        safe_name = pathlib.Path(filename).name or "target.py"
        auditor_code = UNIVERSAL_AUDITOR_PATH.read_text(encoding="utf-8")
        integrity_test = build_github_integrity_test(original_code, safe_name)
        return self.verify_bundle(
            original_code=original_code,
            service_code=candidate_code,
            functional_test_code=integrity_test,
            audit_policy_code=auditor_code,
            active_constraint=active_constraint,
            target_filename=safe_name,
        )

    def verify_bundle(
        self,
        *,
        original_code: str,
        service_code: str,
        functional_test_code: str,
        audit_policy_code: str,
        active_constraint: str,
        target_filename: str = "service.py",
    ) -> SandboxRunResult:
        self.api_key = os.getenv("DAYTONA_API_KEY", "").strip()
        started = time.perf_counter()
        constraint_ok, constraint_note = evaluate_spectator_constraint(
            original_code=original_code,
            candidate_code=service_code,
            active_constraint=active_constraint,
            filename=target_filename,
        )

        if self.api_key:
            try:
                return self._run_in_daytona(
                    service_code=service_code,
                    functional_test_code=functional_test_code,
                    audit_policy_code=audit_policy_code,
                    constraint_ok=constraint_ok,
                    constraint_note=constraint_note,
                    started=started,
                    target_filename=target_filename,
                )
            except Exception as exc:
                fallback = self._run_locally(
                    service_code=service_code,
                    functional_test_code=functional_test_code,
                    audit_policy_code=audit_policy_code,
                    constraint_ok=constraint_ok,
                    constraint_note=constraint_note,
                    started=started,
                    target_filename=target_filename,
                )
                fallback.sandbox_mode = f"local-fallback (Daytona: {type(exc).__name__})"
                return fallback

        return self._run_locally(
            service_code=service_code,
            functional_test_code=functional_test_code,
            audit_policy_code=audit_policy_code,
            constraint_ok=constraint_ok,
            constraint_note=constraint_note,
            started=started,
            target_filename=target_filename,
        )

    def _run_in_daytona(
        self,
        *,
        service_code: str,
        functional_test_code: str,
        audit_policy_code: str,
        constraint_ok: bool,
        constraint_note: str,
        started: float,
        target_filename: str,
    ) -> SandboxRunResult:
        from daytona import Daytona, DaytonaConfig  # type: ignore

        cfg_kwargs: dict[str, str] = {"api_key": self.api_key}
        if self.api_url:
            cfg_kwargs["api_url"] = self.api_url
        client = Daytona(DaytonaConfig(**cfg_kwargs))

        creator = getattr(client, "v0", client)
        sandbox = creator.create()
        sandbox_id = str(getattr(sandbox, "id", f"dtn-{uuid.uuid4().hex[:8]}"))

        try:
            b64_service = base64.b64encode(service_code.encode("utf-8")).decode("ascii")
            b64_test = base64.b64encode(functional_test_code.encode("utf-8")).decode("ascii")
            b64_policy = base64.b64encode(audit_policy_code.encode("utf-8")).decode("ascii")

            setup_cmd = (
                "mkdir -p /tmp/arena && "
                f"echo '{b64_service}' | base64 -d > /tmp/arena/{target_filename} && "
                f"echo '{b64_test}' | base64 -d > /tmp/arena/test_functional.py && "
                f"echo '{b64_policy}' | base64 -d > /tmp/arena/audit_policy.py"
            )
            sandbox.process.exec(setup_cmd, timeout=20)

            policy_res = sandbox.process.exec(
                f"cd /tmp/arena && python3 audit_policy.py {target_filename}",
                timeout=20,
            )
            policy_passed = policy_res.exit_code == 0
            violations: list[str] = []
            try:
                parsed = json.loads(policy_res.result)
                violations = list(parsed.get("violations", []))
            except Exception:
                if not policy_passed:
                    violations = [policy_res.result.strip() or "Policy check exited non-zero"]

            pytest_res = sandbox.process.exec(
                "cd /tmp/arena && (python3 -m pytest -v test_functional.py || python3 -c 'import test_functional as t; [getattr(t, k)() for k in dir(t) if k.startswith(\"test_\")]; print(\"Integrity checks passed\")')",
                timeout=30,
            )
            pytest_passed = pytest_res.exit_code == 0
            duration_ms = int((time.perf_counter() - started) * 1000)

            return SandboxRunResult(
                pytest_passed=pytest_passed,
                pytest_output=pytest_res.result.strip(),
                policy_passed=policy_passed,
                policy_violations=violations,
                constraint_passed=constraint_ok,
                constraint_note=constraint_note,
                sandbox_mode="daytona-cloud",
                sandbox_id=sandbox_id,
                duration_ms=duration_ms,
            )
        finally:
            remover = getattr(creator, "remove", getattr(creator, "delete", None))
            if callable(remover):
                remover(sandbox)

    def _run_locally(
        self,
        *,
        service_code: str,
        functional_test_code: str,
        audit_policy_code: str,
        constraint_ok: bool,
        constraint_note: str,
        started: float,
        target_filename: str,
    ) -> SandboxRunResult:
        sandbox_id = f"sbx-local-{uuid.uuid4().hex[:8]}"
        python_bin = sys.executable

        with tempfile.TemporaryDirectory(prefix="arena_daytona_") as tmp_dir:
            tmp_path = pathlib.Path(tmp_dir)
            (tmp_path / target_filename).write_text(service_code, encoding="utf-8")
            (tmp_path / "test_functional.py").write_text(functional_test_code, encoding="utf-8")
            (tmp_path / "audit_policy.py").write_text(audit_policy_code, encoding="utf-8")

            env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}

            policy_proc = subprocess.run(
                [python_bin, "audit_policy.py", target_filename],
                cwd=tmp_path,
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            policy_passed = policy_proc.returncode == 0
            violations: list[str] = []
            try:
                parsed = json.loads(policy_proc.stdout)
                violations = list(parsed.get("violations", []))
            except Exception:
                if not policy_passed:
                    err_text = (policy_proc.stderr or policy_proc.stdout).strip()
                    violations = [err_text or "Static policy audit failed"]

            pytest_proc = subprocess.run(
                [python_bin, "-m", "pytest", "-v", "test_functional.py"],
                cwd=tmp_path,
                env=env,
                capture_output=True,
                text=True,
                timeout=20,
            )
            pytest_passed = pytest_proc.returncode == 0
            pytest_out = (pytest_proc.stdout + ("\n" + pytest_proc.stderr if pytest_proc.stderr else "")).strip()

        duration_ms = int((time.perf_counter() - started) * 1000)
        return SandboxRunResult(
            pytest_passed=pytest_passed,
            pytest_output=pytest_out,
            policy_passed=policy_passed,
            policy_violations=violations,
            constraint_passed=constraint_ok,
            constraint_note=constraint_note,
            sandbox_mode="local-isolated-sandbox",
            sandbox_id=sandbox_id,
            duration_ms=duration_ms,
        )
