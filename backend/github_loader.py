"""Fetches and scans public GitHub repositories or individual GitHub file URLs."""

from __future__ import annotations

import os
import pathlib
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
import httpx

from backend.universal_auditor import IssueItem, scan_source

SUPPORTED_EXTS = {".py", ".js", ".ts"}
SKIP_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    "migrations",
    "tests",
    "test",
    "docs",
}
PRIORITY_NAMES = {
    "user_model.py": 30,
    "users.py": 28,
    "auth.py": 28,
    "views.py": 26,
    "routes.py": 25,
    "api.py": 25,
    "app.py": 24,
    "main.py": 22,
    "server.py": 22,
    "db.py": 22,
    "config.py": 20,
    "index.js": 20,
    "server.js": 20,
}

SAMPLE_GITHUB_TARGETS = [
    {
        "label": "erev0s/VAmPI (Vulnerable Flask API)",
        "url": "https://github.com/erev0s/VAmPI",
    },
    {
        "label": "fportantier/vulpy (Vulnerable Python Web App)",
        "url": "https://github.com/fportantier/vulpy",
    },
    {
        "label": "anxolerd/dvpwa (Damn Vulnerable Python App)",
        "url": "https://github.com/anxolerd/dvpwa",
    },
]


@dataclass
class RepoFileCandidate:
    rel_path: str
    code: str
    issues: list[IssueItem] = field(default_factory=list)

    @property
    def cwe_summary(self) -> str:
        if not self.issues:
            return "Clean / Hardening Check"
        top = self.issues[0]
        extra = f" (+{len(self.issues) - 1} more)" if len(self.issues) > 1 else ""
        return f"{top.cwe}: {top.title}{extra}"


@dataclass
class LoadedGitHubTarget:
    repo_url: str
    repo_label: str
    selected_path: str
    source_code: str
    issues: list[IssueItem]
    candidate_files: list[RepoFileCandidate]


BLOB_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/#?]+)/blob/(?P<branch>[^/]+)/(?P<path>.+)$"
)
RAW_RE = re.compile(
    r"^https?://raw\.githubusercontent\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/(?P<branch>[^/]+)/(?P<path>.+)$"
)
REPO_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/#?]+)(?:/tree/(?P<branch>[^/]+)(?:/(?P<subpath>.+))?)?/?$"
)


async def load_github_target(url: str, preferred_path: str | None = None) -> LoadedGitHubTarget:
    """Load either a direct GitHub file link or clone & scan a public GitHub repository."""
    clean_url = url.strip()
    if clean_url.endswith(".git"):
        clean_url = clean_url[:-4]

    # 1. Direct GitHub /blob/ or raw.githubusercontent.com file link
    blob_m = BLOB_RE.match(clean_url) or RAW_RE.match(clean_url)
    if blob_m:
        owner = blob_m.group("owner")
        repo = blob_m.group("repo")
        branch = blob_m.group("branch")
        rel_path = blob_m.group("path")
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{rel_path}"
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.get(raw_url)
            resp.raise_for_status()
            code = resp.text

        issues = scan_source(code, rel_path)
        cand = RepoFileCandidate(rel_path=rel_path, code=code, issues=issues)
        return LoadedGitHubTarget(
            repo_url=clean_url,
            repo_label=f"{owner}/{repo}",
            selected_path=rel_path,
            source_code=code,
            issues=issues,
            candidate_files=[cand],
        )

    # 2. Full GitHub Repository URL -> shallow clone & scan
    repo_m = REPO_RE.match(clean_url)
    if not repo_m:
        raise ValueError(
            "Please paste a valid public GitHub URL (e.g. https://github.com/owner/repo or https://github.com/owner/repo/blob/main/app.py)."
        )

    owner = repo_m.group("owner")
    repo = repo_m.group("repo")
    branch = repo_m.group("branch")
    subpath = repo_m.group("subpath") or ""
    clone_url = f"https://github.com/{owner}/{repo}.git"

    candidates = _shallow_clone_and_scan(clone_url, branch=branch, subpath=subpath)
    if not candidates:
        raise ValueError(f"No supported source files (.py, .js, .ts) found in {owner}/{repo}.")

    selected = candidates[0]
    if preferred_path:
        for c in candidates:
            if c.rel_path == preferred_path:
                selected = c
                break

    return LoadedGitHubTarget(
        repo_url=f"https://github.com/{owner}/{repo}",
        repo_label=f"{owner}/{repo}",
        selected_path=selected.rel_path,
        source_code=selected.code,
        issues=selected.issues,
        candidate_files=candidates[:8],
    )


def _shallow_clone_and_scan(
    clone_url: str,
    branch: str | None = None,
    subpath: str = "",
) -> list[RepoFileCandidate]:
    with tempfile.TemporaryDirectory(prefix="arena_gh_") as tmp_dir:
        cmd = ["git", "clone", "--depth", "1"]
        if branch:
            cmd.extend(["--branch", branch])
        cmd.extend([clone_url, tmp_dir])

        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=25)
        if proc.returncode != 0:
            raise ValueError(f"Could not clone GitHub repository: {(proc.stderr or proc.stdout).strip()}")

        root = pathlib.Path(tmp_dir)
        search_root = root / subpath if subpath else root
        if not search_root.exists():
            search_root = root

        scored: list[tuple[int, RepoFileCandidate]] = []
        for file_path in search_root.rglob("*"):
            if not file_path.is_file():
                continue
            rel_parts = file_path.relative_to(root).parts
            if any(part in SKIP_DIRS or part.startswith(".") for part in rel_parts):
                continue
            if file_path.suffix.lower() not in SUPPORTED_EXTS:
                continue
            if file_path.name.startswith("test_") or file_path.name.endswith("_test.py"):
                continue
            try:
                size = file_path.stat().st_size
                if size < 40 or size > 40_000:
                    continue
                code = file_path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            rel_str = str(file_path.relative_to(root))
            issues = scan_source(code, file_path.name)
            score = len(issues) * 100 + PRIORITY_NAMES.get(file_path.name.lower(), 0)
            scored.append((score, RepoFileCandidate(rel_path=rel_str, code=code, issues=issues)))

        scored.sort(key=lambda item: (-item[0], item[1].rel_path))
        return [item[1] for item in scored]
