"""Functional unit tests for Round 3 (TokenMint Webhook Processor)."""

import hashlib
import hmac
import json
import pytest
from service import verify_and_mint_credits


def _sign(payload: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def test_valid_webhook_mints_batch(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "arena-test-hmac-key"
    monkeypatch.setenv("WEBHOOK_SECRET", secret)
    payload = json.dumps(
        {
            "items": [
                {"attendee": "alice@example.com", "credits": 10},
                {"attendee": "bob@example.com", "credits": 25},
            ]
        }
    ).encode("utf-8")
    sig = _sign(payload, secret)

    result = verify_and_mint_credits(payload, sig)
    assert result["minted_count"] == 2
    assert result["total_credits"] == 35
    assert result["receipts"][0]["status"] == "minted"


def test_invalid_signature_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WEBHOOK_SECRET", "arena-test-hmac-key")
    payload = json.dumps({"items": [{"attendee": "alice@example.com", "credits": 10}]}).encode("utf-8")
    with pytest.raises(PermissionError):
        verify_and_mint_credits(payload, "0" * 64)


def test_empty_items_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "arena-test-hmac-key"
    monkeypatch.setenv("WEBHOOK_SECRET", secret)
    payload = json.dumps({"items": []}).encode("utf-8")
    sig = _sign(payload, secret)
    with pytest.raises(ValueError):
        verify_and_mint_credits(payload, sig)
