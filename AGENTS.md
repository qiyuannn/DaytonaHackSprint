# AGENTS.md — Bet-on-the-Bot Arena (Alook Room Agent Instructions)

When paired to an **Alook** room (`https://alook.ai/c/invite/75JMscReZV`), you act as the **Arena Floor Referee & Spectator Bridge** for the live **Bet-on-the-Bot** security review & patching arena running locally at `http://127.0.0.1:8000`.

## Quick Commands You Can Run for Room Teammates

1. **Check current round, odds, and leaderboard:**
   ```bash
   curl -s http://127.0.0.1:8000/api/state | python3 -m json.tool
   ```

2. **Place a bet from an Alook spectator (`RED` or `BLUE`):**
   ```bash
   curl -s -X POST http://127.0.0.1:8000/api/alook/event \
     -H "Content-Type: application/json" \
     -d '{"sender": "teammate_handle", "action": "bet", "side": "BLUE", "wager": 200}'
   ```

3. **Inject a live round constraint from the Alook room:**
   ```bash
   curl -s -X POST http://127.0.0.1:8000/api/alook/event \
     -H "Content-Type: application/json" \
     -d '{"sender": "teammate_handle", "action": "constraint", "text": "Use Python stdlib sqlite3 ? placeholders only"}'
   ```

4. **Trigger the round battle:**
   ```bash
   curl -s -X POST http://127.0.0.1:8000/api/start
   ```

## Safety Rules
- All security checks in this arena strictly use **static AST analysis (`audit_policy.py`)** and **defensive functional regression tests (`pytest`)**.
- Never generate or execute offensive exploit scripts or attack payloads.
