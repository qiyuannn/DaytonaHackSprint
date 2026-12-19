"""Round 3 Target Service: TokenMint Sponsor Credit Webhook Processor."""

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

# INSECURE PATTERN (CWE-798): Hardcoded signing secret in source code
WEBHOOK_SECRET = "arena-test-hmac-key"


def verify_and_mint_credits(payload_bytes: bytes, signature_hex: str) -> dict[str, Any]:
    """Verify webhook HMAC-SHA256 signature and mint credit vouchers for batch items."""
    expected_sig = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        payload_bytes,
        hashlib.sha256,
    ).hexdigest()

    # INSECURE PATTERN (CWE-208): Non-constant-time string equality comparison on HMAC
    if signature_hex != expected_sig:
        raise PermissionError("Invalid webhook signature")

    body = json.loads(payload_bytes.decode("utf-8"))
    items = body.get("items", [])
    if not isinstance(items, list) or len(items) == 0:
        raise ValueError("Webhook batch must include a non-empty 'items' list")

    # INSECURE PATTERN (CWE-770): Unbounded batch allocation without upper size cap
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
