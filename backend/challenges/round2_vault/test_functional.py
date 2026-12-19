"""Functional unit tests for Round 2 (VaultService)."""

import pytest
from service import VaultService


def test_owner_can_read_and_update_own_vault() -> None:
    svc = VaultService()
    summary = svc.get_vault_summary("u_alice", "member", "vault_101")
    assert summary["owner_id"] == "u_alice"
    assert summary["daily_limit_usd"] == 100

    updated = svc.update_daily_limit("u_alice", "member", "vault_101", 175)
    assert updated["daily_limit_usd"] == 175


def test_admin_can_inspect_and_manage_vaults() -> None:
    svc = VaultService()
    summary = svc.get_vault_summary("u_ops", "admin", "vault_202")
    assert summary["owner_id"] == "u_bob"
    updated = svc.update_daily_limit("u_ops", "admin", "vault_202", 450)
    assert updated["daily_limit_usd"] == 450


def test_missing_vault_and_invalid_limit_errors() -> None:
    svc = VaultService()
    with pytest.raises(KeyError):
        svc.get_vault_summary("u_alice", "member", "vault_999")
    with pytest.raises(ValueError):
        svc.update_daily_limit("u_alice", "member", "vault_101", 0)
