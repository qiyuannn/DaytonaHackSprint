"""Defensive Static Auditor (Nosana / Qwen) and Patcher (Qwen Cloud) LLM agents."""

from __future__ import annotations

import difflib
import json
import os
import pathlib
import re
import httpx

from backend.challenges.catalog import ChallengeSpec
from backend.models import AuditFinding, PatchProposal
from backend.universal_auditor import auto_remediate_source, scan_source


def compute_unified_diff(original: str, patched: str, filename: str = "service.py") -> str:
    diff_lines = difflib.unified_diff(
        original.splitlines(keepends=True),
        patched.splitlines(keepends=True),
        fromfile=f"a/{filename}",
        tofile=f"b/{filename}",
        n=3,
    )
    return "".join(diff_lines)


def _strip_code_fences(text: str) -> str:
    fenced = re.search(r"```(?:python|javascript|typescript|ts|js|json)?\s*\n(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced.group(1).strip()
    return text.strip()


class ArenaAgentService:
    """Orchestrates Nosana (Red Static Code Auditor) and Qwen Cloud (Blue Patcher)."""

    def __init__(self) -> None:
        self._refresh_env()

    def _refresh_env(self) -> None:
        self.qwen_api_key = os.getenv("QWEN_API_KEY", "").strip()
        self.qwen_base_url = os.getenv(
            "QWEN_BASE_URL", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
        ).rstrip("/")
        self.qwen_model = os.getenv("QWEN_MODEL", "qwen-plus").strip()

        self.nosana_api_key = os.getenv("NOSANA_API_KEY", "").strip()
        self.nosana_base_url = os.getenv("NOSANA_BASE_URL", "").rstrip("/")
        self.nosana_model = os.getenv("NOSANA_MODEL", "qwen2.5-coder-7b-instruct").strip()

    @property
    def qwen_status(self) -> str:
        self._refresh_env()
        return f"Qwen Cloud ({self.qwen_model})" if self.qwen_api_key else "Auto-Patcher Engine"

    @property
    def nosana_status(self) -> str:
        self._refresh_env()
        if self.nosana_base_url:
            return f"Nosana GPU ({self.nosana_model})"
        if self.qwen_api_key:
            return f"Qwen Auditor ({self.qwen_model})"
        return "AST Scanner Engine"

    async def _chat_completion(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(f"{base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"])

    async def run_red_github_audit(
        self,
        *,
        repo_label: str,
        file_path: str,
        source_code: str,
        policy_violations: list[str],
    ) -> AuditFinding:
        """Statically audit an imported GitHub file (never generating offensive payloads)."""
        self._refresh_env()
        issues = scan_source(source_code, file_path)
        top_cwe = issues[0].cwe + ": " + issues[0].title if issues else "CWE-710: Security Hardening Review"
        top_sev = issues[0].severity if issues else "LOW"
        lines_str = (
            f"{file_path}:" + ",".join(str(i.line) for i in issues[:4])
            if issues
            else f"{file_path}:1"
        )
        default_summary = (
            f"Found {len(issues)} security weakness(es) in `{file_path}`: "
            + "; ".join(f"{i.cwe} ({i.title} at line {i.line})" for i in issues[:3])
            if issues
            else f"Scanned `{file_path}` — no critical AST violations detected; performing defensive hardening check."
        )
        default_root = issues[0].detail if issues else "Code passes baseline AST patterns."
        default_plan = "Remediate all flagged CWE lines while keeping public classes, functions, and syntax intact."

        base_url = self.nosana_base_url or (self.qwen_base_url if self.qwen_api_key else "")
        api_key = self.nosana_api_key or self.qwen_api_key
        model_name = self.nosana_model if self.nosana_base_url else self.qwen_model
        provider_tag = f"nosana:{model_name}" if self.nosana_base_url else f"qwen:{model_name}"

        if base_url and (api_key or self.nosana_base_url):
            try:
                sys_prompt = (
                    "You are a strictly defensive static code auditor. "
                    "Inspect the provided GitHub source file for CWE security flaws. "
                    "Return ONLY valid JSON with keys: cwe, severity, location, summary, root_cause, remediation_plan. "
                    "Never output exploit payloads, attack scripts, or offensive instructions."
                )
                usr_prompt = (
                    f"GitHub Repo: {repo_label} | File: {file_path}\n"
                    f"AST Scanner Signals: {json.dumps(policy_violations)}\n\n"
                    f"Source Code:\n```\n{source_code}\n```"
                )
                raw = await self._chat_completion(
                    base_url=base_url,
                    api_key=api_key,
                    model=model_name,
                    system_prompt=sys_prompt,
                    user_prompt=usr_prompt,
                )
                parsed = json.loads(_strip_code_fences(raw))
                return AuditFinding(
                    cwe=str(parsed.get("cwe", top_cwe)),
                    severity=str(parsed.get("severity", top_sev)).upper(),
                    location=str(parsed.get("location", lines_str)),
                    summary=str(parsed.get("summary", default_summary)),
                    root_cause=str(parsed.get("root_cause", default_root)),
                    remediation_plan=str(parsed.get("remediation_plan", default_plan)),
                    policy_violations=policy_violations,
                    model_used=provider_tag,
                )
            except Exception:
                pass

        return AuditFinding(
            cwe=top_cwe,
            severity=top_sev,
            location=lines_str,
            summary=default_summary,
            root_cause=default_root,
            remediation_plan=default_plan,
            policy_violations=policy_violations,
            model_used="ast-static-auditor",
        )

    async def run_blue_github_patcher(
        self,
        *,
        file_path: str,
        source_code: str,
        finding: AuditFinding,
        active_constraint: str,
    ) -> PatchProposal:
        """Generate a clean security patch for an imported GitHub file."""
        self._refresh_env()
        short_name = pathlib.Path(file_path).name

        if self.qwen_api_key:
            try:
                sys_prompt = (
                    "You are Blue Bot, a senior application security engineer. "
                    "Rewrite the provided file to fix every flagged CWE security issue while preserving all "
                    "existing class names, function names, parameters, and syntax, and obeying the Spectator Handicap. "
                    "Return ONLY valid JSON with keys: `explanation` (1 short sentence) and `patched_code` (complete file)."
                )
                usr_prompt = (
                    f"File: {file_path}\n"
                    f"Audit Finding ({finding.cwe}): {finding.summary}\n"
                    f"AST Violations to Eliminate: {json.dumps(finding.policy_violations)}\n"
                    f"Spectator Rule / Handicap: {active_constraint}\n\n"
                    f"Original Code:\n```\n{source_code}\n```"
                )
                raw = await self._chat_completion(
                    base_url=self.qwen_base_url,
                    api_key=self.qwen_api_key,
                    model=self.qwen_model,
                    system_prompt=sys_prompt,
                    user_prompt=usr_prompt,
                )
                parsed = json.loads(_strip_code_fences(raw))
                patched_code = _strip_code_fences(str(parsed["patched_code"])) + "\n"
                explanation = str(parsed.get("explanation", "Remediated flagged security issues."))
                diff_text = compute_unified_diff(source_code, patched_code, filename=short_name)
                return PatchProposal(
                    patched_code=patched_code,
                    unified_diff=diff_text,
                    explanation=explanation,
                    model_used=f"qwen-cloud:{self.qwen_model}",
                    line_count=len(patched_code.splitlines()),
                )
            except Exception:
                pass

        patched_code, summary = auto_remediate_source(source_code, short_name)
        if not patched_code.endswith("\n"):
            patched_code += "\n"
        diff_text = compute_unified_diff(source_code, patched_code, filename=short_name)
        return PatchProposal(
            patched_code=patched_code,
            unified_diff=diff_text,
            explanation=summary,
            model_used="auto-patcher",
            line_count=len(patched_code.splitlines()),
        )

    # Built-in challenge methods retained for compatibility & automated test suite
    async def run_red_static_audit(
        self,
        challenge: ChallengeSpec,
        policy_violations: list[str],
    ) -> AuditFinding:
        return AuditFinding(
            cwe=challenge.cwe,
            severity=challenge.severity,
            location=challenge.demo_audit_lines,
            summary=challenge.demo_audit_summary,
            root_cause=challenge.demo_audit_root_cause,
            remediation_plan=challenge.demo_remediation_plan,
            policy_violations=policy_violations,
            model_used=self.nosana_status,
        )

    async def run_blue_patcher(
        self,
        challenge: ChallengeSpec,
        finding: AuditFinding,
        active_constraint: str,
    ) -> PatchProposal:
        if self.qwen_api_key:
            return await self.run_blue_github_patcher(
                file_path="service.py",
                source_code=challenge.source_code,
                finding=finding,
                active_constraint=active_constraint,
            )
        patched_code = challenge.demo_patched_code.strip() + "\n"
        diff_text = compute_unified_diff(challenge.source_code, patched_code)
        return PatchProposal(
            patched_code=patched_code,
            unified_diff=diff_text,
            explanation=challenge.demo_remediation_plan,
            model_used="qwen-plus (demo)",
            line_count=len(patched_code.splitlines()),
        )
