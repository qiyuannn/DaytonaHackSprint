"""End-to-end integration tests for Bet-on-the-Bot Arena API and all 3 rounds."""

from __future__ import annotations

import asyncio
import httpx

from backend.main import app, orchestrator


def test_all_three_rounds_blue_victory_and_payouts() -> None:
    async def _run() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            state_resp = await client.get("/api/state")
            assert state_resp.status_code == 200
            assert len(state_resp.json()["challenges"]) == 3

            for challenge_id in ["round1_ledger", "round2_vault", "round3_webhook"]:
                sel = await client.post("/api/challenge", json={"challenge_id": challenge_id})
                assert sel.status_code == 200

                bet = await client.post(
                    "/api/bets",
                    json={"spectator": "test_judge", "side": "BLUE", "wager": 200, "source": "arena"},
                )
                assert bet.status_code == 200

                battle = await client.post("/api/start?fast=true")
                assert battle.status_code == 200
                data = battle.json()
                assert data["phase"] == "SETTLED"
                assert data["winner"] == "BLUE"
                assert data["posture"] == "HARDENED"
                assert data["verification"]["pytest_passed"] is True
                assert data["verification"]["policy_passed"] is True
                assert data["verification"]["constraint_passed"] is True

    asyncio.run(_run())


def test_high_stakes_constraint_triggers_red_upset_and_alook_event() -> None:
    async def _run() -> None:
        orchestrator.reset_round_state(increment_round=False)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            await client.post("/api/challenge", json={"challenge_id": "round1_ledger"})

            alook_rule = await client.post(
                "/api/alook/event",
                json={
                    "sender": "alook_challenger",
                    "action": "constraint",
                    "text": "[High-Stakes] Ultra-compact remediation: <= 30 lines total",
                },
            )
            assert alook_rule.status_code == 200

            await client.post(
                "/api/alook/event",
                json={"sender": "alook_challenger", "action": "bet", "side": "RED", "wager": 250},
            )

            battle = await client.post("/api/start?fast=true")
            assert battle.status_code == 200
            data = battle.json()
            assert data["winner"] == "RED"
            assert data["posture"] == "POLICY_FAILED"
            assert data["verification"]["constraint_passed"] is False

    asyncio.run(_run())

def test_github_mode_vampi_battle() -> None:
    async def _run() -> None:
        from backend.main import ArenaOrchestrator

        fresh = ArenaOrchestrator()
        result = await fresh.execute_battle(pace_seconds=0.0)
        assert result.target_mode == "github"
        assert result.winner == "BLUE"
        assert result.red_hp == 0
        assert result.verification is not None
        assert result.verification.pytest_passed is True
        assert result.verification.policy_passed is True

    asyncio.run(_run())

def test_multi_round_rotates_files_and_varies_winners() -> None:
    async def _run() -> None:
        from backend.main import ArenaOrchestrator

        fresh = ArenaOrchestrator()
        r1 = await fresh.execute_battle(pace_seconds=0.0)
        assert r1.selected_file == "models/user_model.py"
        assert r1.winner == "BLUE"

        # Next round should automatically rotate to config.py and trigger Red upset on fail-closed secret check!
        r2 = await fresh.execute_battle(pace_seconds=0.0)
        assert r2.selected_file == "config.py"
        assert r2.winner == "RED"

        # Round 3 should rotate to app.py and Blue wins!
        r3 = await fresh.execute_battle(pace_seconds=0.0)
        assert r3.selected_file == "app.py"
        assert r3.winner == "BLUE"

    asyncio.run(_run())
