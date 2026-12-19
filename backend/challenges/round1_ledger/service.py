"""Round 1 Target Service: LedgerSearch Repository."""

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
        # INSECURE PATTERN (CWE-89): Direct string interpolation in SQL query construction
        if category:
            query = (
                f"SELECT id, owner, category, amount_cents, memo "
                f"FROM ledger_entries WHERE owner = '{owner}' AND category = '{category}' "
                f"ORDER BY id ASC"
            )
        else:
            query = (
                f"SELECT id, owner, category, amount_cents, memo "
                f"FROM ledger_entries WHERE owner = '{owner}' "
                f"ORDER BY id ASC"
            )
        rows = cur.execute(query).fetchall()
        return [dict(row) for row in rows]

    def get_total_cents(self, owner: str) -> int:
        """Return total spend in cents for `owner`."""
        cur = self.conn.cursor()
        # INSECURE PATTERN (CWE-89): Direct string concatenation in SQL query
        query = "SELECT COALESCE(SUM(amount_cents), 0) AS total FROM ledger_entries WHERE owner = '" + owner + "'"
        row = cur.execute(query).fetchone()
        return int(row["total"]) if row else 0
