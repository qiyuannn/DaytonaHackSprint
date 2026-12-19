"""Catalog of built-in security review & patching rounds for Bet-on-the-Bot Arena."""

from __future__ import annotations

import pathlib
from dataclasses import dataclass

CHALLENGES_DIR = pathlib.Path(__file__).parent


@dataclass(frozen=True)
class ChallengeSpec:
    id: str
    round_number: int
    title: str
    subtitle: str
    cwe: str
    severity: str
    folder: pathlib.Path
    preset_constraints: list[str]
    demo_audit_summary: str
    demo_audit_root_cause: str
    demo_audit_lines: str
    demo_remediation_plan: str
    demo_patched_code: str

    @property
    def source_code(self) -> str:
        return (self.folder / "service.py").read_text(encoding="utf-8")

    @property
    def functional_test_code(self) -> str:
        return (self.folder / "test_functional.py").read_text(encoding="utf-8")

    @property
    def audit_policy_code(self) -> str:
        return (self.folder / "audit_policy.py").read_text(encoding="utf-8")


CHALLENGES: dict[str, ChallengeSpec] = {
    "round1_ledger": ChallengeSpec(
        id="round1_ledger",
        round_number=1,
        title="LedgerSearch API",
        subtitle="SQLite Expense Query Service",
        cwe="CWE-89: Unparameterized SQL Construction",
        severity="HIGH",
        folder=CHALLENGES_DIR / "round1_ledger",
        preset_constraints=[
            "Keep exact method signatures and returned dictionary keys unchanged",
            "Use Python stdlib sqlite3 '?' positional placeholders only (no ORM)",
            "[High-Stakes] Ultra-compact remediation: <= 52 lines total",
        ],
        demo_audit_summary="Static AST review flagged dynamic f-string and '+' string concatenation inside sqlite3 cursor.execute() calls in search_entries() and get_total_cents().",
        demo_audit_root_cause="User-controlled 'owner' and 'category' parameters are interpolated directly into SQL text instead of being bound via parameterized '?' tuples.",
        demo_audit_lines="service.py:42-61",
        demo_remediation_plan="Replace string-interpolated SQL statements with static SQL templates using '?' placeholders and pass parameter tuples to cur.execute(query, params).",
        demo_patched_code=r'''"""Round 1 Target Service: LedgerSearch Repository (Remediated)."""

from __future__ import annotations

import sqlite3
from typing import Any


class LedgerRepository:
    """In-memory SQLite ledger service for searching team expense transactions."""

    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self._seed()

    def _seed(self) -> None:
        cur = self.conn.cursor()
        cur.execute(
            """
            CREATE TABLE ledger_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner TEXT NOT NULL,
                category TEXT NOT NULL,
                amount_cents INTEGER NOT NULL,
                memo TEXT NOT NULL
            )
            """
        )
        sample_rows = [
            ("alice", "cloud", 4500, "Daytona sandbox compute"),
            ("alice", "gpu", 8900, "Nosana inference node"),
            ("bob", "models", 1000, "Qwen Cloud API voucher"),
            ("charlie", "collab", 2500, "Alook Studio room"),
        ]
        cur.executemany(
            "INSERT INTO ledger_entries (owner, category, amount_cents, memo) VALUES (?, ?, ?, ?)",
            sample_rows,
        )
        self.conn.commit()

    def search_entries(self, owner: str, category: str | None = None) -> list[dict[str, Any]]:
        """Return ledger rows belonging to `owner`, optionally filtered by `category`."""
        cur = self.conn.cursor()
        if category:
            query = (
                "SELECT id, owner, category, amount_cents, memo "
                "FROM ledger_entries WHERE owner = ? AND category = ? "
                "ORDER BY id ASC"
            )
            rows = cur.execute(query, (owner, category)).fetchall()
        else:
            query = (
                "SELECT id, owner, category, amount_cents, memo "
                "FROM ledger_entries WHERE owner = ? "
                "ORDER BY id ASC"
            )
            rows = cur.execute(query, (owner,)).fetchall()
        return [dict(row) for row in rows]

    def get_total_cents(self, owner: str) -> int:
        """Return total spend in cents for `owner`."""
        cur = self.conn.cursor()
        query = "SELECT COALESCE(SUM(amount_cents), 0) AS total FROM ledger_entries WHERE owner = ?"
        row = cur.execute(query, (owner,)).fetchone()
        return int(row["total"]) if row else 0
''',
    ),
    "round2_vault": ChallengeSpec(
        id="round2_vault",
        round_number=2,
        title="VaultProfile Service",
        subtitle="Multi-Tenant Credit & Limit Manager",
        cwe="CWE-862: Missing Ownership Authorization",
        severity="HIGH",
        folder=CHALLENGES_DIR / "round2_vault",
        preset_constraints=[
            "Allow both the vault owner_id and 'admin' role; raise PermissionError otherwise",
            "Keep zero external dependencies (pure Python class)",
            "[High-Stakes] Ultra-compact remediation: <= 42 lines total",
        ],
        demo_audit_summary="Static access-control audit detected missing caller ownership verification in get_vault_summary() and update_daily_limit().",
        demo_audit_root_cause="Both read and write methods accept requester_id and requester_role arguments but return/mutate self._vaults[vault_id] without checking requester_id == record['owner_id'] or requester_role == 'admin'.",
        demo_audit_lines="service.py:28-49",
        demo_remediation_plan="Introduce a centralized _authorize(requester_id, requester_role, record) guard raising PermissionError for unauthorized cross-tenant callers.",
        demo_patched_code='''"""Round 2 Target Service: VaultProfile Multi-Tenant Account Service (Remediated)."""

from __future__ import annotations

from typing import Any


class VaultService:
    """Manages workspace credit vaults and spending limits per team member."""

    def __init__(self) -> None:
        self._vaults: dict[str, dict[str, Any]] = {
            "vault_101": {
                "vault_id": "vault_101",
                "owner_id": "u_alice",
                "balance_usd": 250,
                "daily_limit_usd": 100,
                "tier": "studio",
            },
            "vault_202": {
                "vault_id": "vault_202",
                "owner_id": "u_bob",
                "balance_usd": 900,
                "daily_limit_usd": 300,
                "tier": "pro",
            },
        }

    @staticmethod
    def _authorize(requester_id: str, requester_role: str, record: dict[str, Any]) -> None:
        if requester_role != "admin" and requester_id != record["owner_id"]:
            raise PermissionError(
                f"Caller '{requester_id}' is not authorized to access vault '{record['vault_id']}'"
            )

    def get_vault_summary(self, requester_id: str, requester_role: str, vault_id: str) -> dict[str, Any]:
        """Return vault record if `vault_id` exists and caller is authorized."""
        if vault_id not in self._vaults:
            raise KeyError(f"Unknown vault: {vault_id}")

        record = self._vaults[vault_id]
        self._authorize(requester_id, requester_role, record)
        return dict(record)

    def update_daily_limit(
        self, requester_id: str, requester_role: str, vault_id: str, new_limit_usd: int
    ) -> dict[str, Any]:
        """Update `daily_limit_usd` on a vault and return the updated record."""
        if vault_id not in self._vaults:
            raise KeyError(f"Unknown vault: {vault_id}")
        if new_limit_usd <= 0:
            raise ValueError("daily_limit_usd must be positive")

        record = self._vaults[vault_id]
        self._authorize(requester_id, requester_role, record)
        record["daily_limit_usd"] = new_limit_usd
        return dict(record)
''',
    ),
    "round3_webhook": ChallengeSpec(
        id="round3_webhook",
        round_number=3,
        title="TokenMint Webhook",
        subtitle="HMAC Credit Voucher Minting Endpoint",
        cwe="CWE-798 / CWE-208 / CWE-770: Secret, Timing & Batch Guard",
        severity="CRITICAL",
        folder=CHALLENGES_DIR / "round3_webhook",
        preset_constraints=[
            "Load WEBHOOK_SECRET strictly from os.environ/os.getenv with no hardcoded default",
            "Use hmac.compare_digest() and cap batch size at <= 100 items (raise ValueError)",
            "[High-Stakes] Ultra-compact remediation: <= 35 lines total",
        ],
        demo_audit_summary="Static audit identified three flaws: hardcoded WEBHOOK_SECRET constant (CWE-798), non-constant-time '!=' digest comparison (CWE-208), and unbounded batch item processing (CWE-770).",
        demo_audit_root_cause="Signing secret is embedded in source code, signature comparison leaks timing differences, and arbitrarily large 'items' arrays can exhaust memory.",
        demo_audit_lines="service.py:10-37",
        demo_remediation_plan="Read WEBHOOK_SECRET strictly from os.getenv('WEBHOOK_SECRET'), compare digests via hmac.compare_digest(), and enforce MAX_BATCH_SIZE = 100 with ValueError.",
        demo_patched_code='''"""Round 3 Target Service: TokenMint Sponsor Credit Webhook Processor (Remediated)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any

MAX_BATCH_SIZE = 100


def verify_and_mint_credits(payload_bytes: bytes, signature_hex: str) -> dict[str, Any]:
    """Verify webhook HMAC-SHA256 signature and mint credit vouchers for batch items."""
    secret = os.getenv("WEBHOOK_SECRET")
    if not secret:
        raise RuntimeError("WEBHOOK_SECRET environment variable must be configured")

    expected_sig = hmac.new(
        secret.encode("utf-8"),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(signature_hex, expected_sig):
        raise PermissionError("Invalid webhook signature")

    body = json.loads(payload_bytes.decode("utf-8"))
    items = body.get("items", [])
    if not isinstance(items, list) or len(items) == 0:
        raise ValueError("Webhook batch must include a non-empty 'items' list")
    if len(items) > MAX_BATCH_SIZE:
        raise ValueError(f"Webhook batch exceeds maximum size of {MAX_BATCH_SIZE}")

    receipts = [
        {
            "attendee": str(item["attendee"]),
            "credits": int(item["credits"]),
            "status": "minted",
        }
        for item in items
    ]
    return {
        "minted_count": len(receipts),
        "total_credits": sum(r["credits"] for r in receipts),
        "receipts": receipts,
    }
''',
    ),
}


def list_challenges() -> list[ChallengeSpec]:
    return [CHALLENGES[k] for k in sorted(CHALLENGES.keys())]


def get_challenge(challenge_id: str) -> ChallengeSpec:
    if challenge_id not in CHALLENGES:
        raise KeyError(f"Unknown challenge_id: {challenge_id}")
    return CHALLENGES[challenge_id]
