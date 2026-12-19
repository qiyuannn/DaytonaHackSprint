"""Round 2 Target Service: VaultProfile Multi-Tenant Account Service."""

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

    def get_vault_summary(self, requester_id: str, requester_role: str, vault_id: str) -> dict[str, Any]:
        """Return vault record if `vault_id` exists."""
        if vault_id not in self._vaults:
            raise KeyError(f"Unknown vault: {vault_id}")

        # INSECURE PATTERN (CWE-862): Missing ownership / role authorization check
        record = self._vaults[vault_id]
        return dict(record)

    def update_daily_limit(
        self, requester_id: str, requester_role: str, vault_id: str, new_limit_usd: int
    ) -> dict[str, Any]:
        """Update `daily_limit_usd` on a vault and return the updated record."""
        if vault_id not in self._vaults:
            raise KeyError(f"Unknown vault: {vault_id}")
        if new_limit_usd <= 0:
            raise ValueError("daily_limit_usd must be positive")

        # INSECURE PATTERN (CWE-862): Any caller can mutate another user's vault limit
        record = self._vaults[vault_id]
        record["daily_limit_usd"] = new_limit_usd
        return dict(record)
