# Bet-on-the-Bot: Live AI Security Review & Patching Arena

Built for **Daytona HackSprint Singapore** — an interactive, esports-style **Static Security Auditor (Red Team) vs. Defensive Patcher (Blue Team)** visual arena where spectators place bets, inject live code constraints, and watch patches get verified inside isolated **Daytona** sandboxes.

> **Safety & Design Note:** Red Team operates strictly as a **non-weaponized Static Source/AST Auditor** (flagging CWE patterns such as `CWE-89`, `CWE-862`, `CWE-798`, `CWE-208`, and `CWE-770` via Python AST inspection without generating or executing exploit payloads), while Blue Team generates defensive code patches verified against both `pytest` functional suites and static AST policy gates.

---

## Sponsor Integrations
- **Daytona (`backend/sandbox/daytona_runner.py`):** Runs baseline AST policy audits, applies Blue Team's candidate patch, and executes `pytest` + static policy checks inside a clean Daytona sandbox (with automatic fallback to an isolated local temp sandbox if `DAYTONA_API_KEY` is unset).
- **Qwen Cloud (`backend/agents/llm_agents.py`):** Powers the **Blue Team Patcher** via OpenAI-compatible chat completions (`QWEN_API_KEY`).
- **Nosana (`backend/agents/llm_agents.py`):** Powers the **Red Team Static Code Auditor** via decentralized GPU inference (`NOSANA_BASE_URL` / `NOSANA_API_KEY`).
- **Alook (`backend/integrations/alook_bridge.py` + `AGENTS.md`):** Streams live round updates to your Alook room (`https://alook.ai/c/invite/75JMscReZV`) and accepts `/red`, `/blue`, and `/rule` commands from room participants or paired local agents.

---

## 1-Command Quickstart

```bash
chmod +x start.sh
./start.sh
```

Then open **http://localhost:5173** in your browser!
*(Works immediately out-of-the-box in Demo + Local Isolated Sandbox mode; add your sponsor keys in `.env` at any time to switch to live cloud endpoints.)*

---

## Built-In Arena Rounds
1. **Round 1 — `LedgerSearch API` (`CWE-89`):** Remediate string-interpolated SQLite queries to parameterized `?` queries while preserving functional search & sum tests.
2. **Round 2 — `VaultProfile Service` (`CWE-862`):** Add multi-tenant owner & admin authorization guards (`PermissionError`) without breaking valid caller workflows.
3. **Round 3 — `TokenMint Webhook` (`CWE-798` / `CWE-208` / `CWE-770`):** Replace hardcoded HMAC secret with `os.getenv`, enforce `hmac.compare_digest()`, and cap batch size at `<= 100`.
