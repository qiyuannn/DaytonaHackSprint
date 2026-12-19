"""Alook Multiplayer Room Bridge (outgoing webhook notifications + live room feed)."""

from __future__ import annotations

import datetime as dt
import os
import httpx


class AlookBridge:
    """Syncs round events, spectator hints, and bet results with an Alook shared room."""

    def __init__(self) -> None:
        self.room_invite_url = os.getenv(
            "ALOOK_ROOM_INVITE_URL", "https://alook.ai/c/invite/75JMscReZV"
        ).strip()
        self.webhook_url = os.getenv("ALOOK_WEBHOOK_URL", "").strip()
        self.feed: list[str] = [
            f"[Alook Room Connected] Invite link ready: {self.room_invite_url}",
            "[Alook Bot @Referee] Spectators can vote RED or BLUE and inject live patch constraints!",
        ]

    @property
    def webhook_active(self) -> bool:
        return bool(self.webhook_url)

    def record(self, message: str) -> str:
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        entry = f"[{stamp}] {message}"
        self.feed.append(entry)
        self.feed = self.feed[-30:]
        return entry

    async def broadcast(self, event_type: str, summary: str, metadata: dict[str, object] | None = None) -> None:
        self.record(summary)
        if not self.webhook_url:
            return
        payload = {
            "event": event_type,
            "text": summary,
            "content": summary,
            "room": self.room_invite_url,
            "metadata": metadata or {},
        }
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(self.webhook_url, json=payload)
        except Exception:
            # Never block arena loop if remote webhook fails
            pass
