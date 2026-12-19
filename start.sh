#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[setup] Created .env from .env.example (running in instant Demo + Local Sandbox mode until keys are added)."
fi

cleanup() {
  echo ""
  echo "[shutdown] Stopping Arena servers..."
  kill "${BACKEND_PID:-}" "${FRONTEND_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "============================================================"
echo "  BET-ON-THE-BOT // Live AI Security Arena"
echo "  Backend API : http://127.0.0.1:8000"
echo "  Visual Arena: http://localhost:5173"
echo "============================================================"

"$ROOT_DIR/.venv/bin/uvicorn" backend.main:app --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

cd "$ROOT_DIR/frontend"
npm run dev -- --host 127.0.0.1 --port 5173 &
FRONTEND_PID=$!

wait
