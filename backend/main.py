"""FastAPI + WebSocket Orchestrator for Continuous GitHub Security Brawl."""

from __future__ import annotations

import asyncio
import datetime as dt
import re

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.llm_agents import ArenaAgentService
from backend.challenges.catalog import ChallengeSpec, get_challenge, list_challenges
from backend.github_loader import (
    RepoFileCandidate,
    SAMPLE_GITHUB_TARGETS,
    load_github_target,
)
from backend.integrations.alook_bridge import AlookBridge
from backend.models import (
    AlookInboundEvent,
    ArenaState,
    AuditFinding,
    BetEntry,
    BetRequest,
    ChallengeSummary,
    ConstraintRequest,
    FightCardMove,
    LoadGitHubRequest,
    PatchProposal,
    PhaseType,
    PostureType,
    RepoFileSummary,
    SampleGitHubRepo,
    SelectChallengeRequest,
    SelectRepoFileRequest,
    SpectatorLeader,
    SponsorStatus,
    TerminalEvent,
    VerificationReport,
)
from backend.sandbox.daytona_runner import DaytonaSandboxRunner
from backend.universal_auditor import scan_source

load_dotenv()

app = FastAPI(
    title="Bet-on-the-Bot Continuous Security Brawl API",
    description="Daytona HackSprint Singapore — Continuous Repo-Wide Red vs. Blue Brawl",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STARTER_GITHUB_URL = "https://github.com/erev0s/VAmPI"
STARTER_REPO_LABEL = "erev0s/VAmPI"

STARTER_VAMPI_USER_MODEL = '''import datetime
import jwt
from config import db, vuln_app
from app import vuln, alive
from sqlalchemy.sql import text


class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True, unique=True, autoincrement=True)
    username = db.Column(db.String(128), unique=True, nullable=False)
    password = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(128), nullable=False)
    admin = db.Column(db.Boolean, nullable=False, default=False)

    def json(self):
        return {'username': self.username, 'email': self.email}

    @staticmethod
    def get_user(username):
        if vuln:
            user_query = f"SELECT * FROM users WHERE username = '{username}'"
            query = db.session.execute(text(user_query))
            ret = query.fetchone()
            if ret:
                fin_query = '{"username": "%s", "email": "%s"}' % (ret[1], ret[3])
            else:
                fin_query = None
        else:
            fin_query = User.query.filter_by(username=username).first()
        return fin_query
'''

STARTER_VAMPI_CONFIG = '''import os
import connexion
from flask_sqlalchemy import SQLAlchemy

vuln_app = connexion.App(__name__, specification_dir='./openapi_specs')
SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(vuln_app.app.root_path, 'database/database.db')
vuln_app.app.config['SQLALCHEMY_DATABASE_URI'] = SQLALCHEMY_DATABASE_URI
vuln_app.app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
vuln_app.app.config['SECRET_KEY'] = 'random'
db = SQLAlchemy(vuln_app.app)
'''

STARTER_VAMPI_APP = '''from config import vuln_app
import os

vuln = int(os.getenv('vulnerable', 1))
alive = int(os.getenv('tokentimetolive', 60))


if __name__ == '__main__':
    vuln_app.run(host='0.0.0.0', port=5000, debug=True)
'''

STARTER_VAMPI_AUTH_VIEWS = '''import hashlib
from flask import jsonify, request
from models.user_model import User

RESET_TOKEN = "vampi-static-reset-2026"


def hash_legacy_password(raw_password: str) -> str:
    return hashlib.md5(raw_password.encode("utf-8")).hexdigest()


def debug_dump_account(user_obj: User) -> dict:
    return {
        "username": user_obj.username,
        "password": user_obj.password,
        "digest": hash_legacy_password(user_obj.password),
    }
'''


def _build_constraints_for_code(code: str) -> list[str]:
    total_lines = len(code.splitlines())
    tight_cap = max(8, total_lines - 4)
    return [
        "Preserve all existing public classes, function names, and arguments",
        "Strict Fail-Closed: Empty '' fallback forbidden when loading secrets",
        f"[Crowd Curveball] Ultra-compact patch: <= {tight_cap} lines total",
    ]


def _build_red_move_card(
    original_code: str,
    file_path: str,
    finding: AuditFinding,
    damage_hp: int,
) -> FightCardMove:
    lines = original_code.splitlines()
    issues = scan_source(original_code, file_path)
    if issues:
        sev_rank = {"CRITICAL": 3, "HIGH": 2, "MEDIUM": 1, "LOW": 0}
        ordered = sorted(issues, key=lambda x: (-sev_rank.get(x.severity, 1), x.line))
        first = ordered[0]
        idx = max(0, min(len(lines) - 1, first.line - 1))
        broken_line = f"Line {first.line}: {lines[idx].strip()}"
        extra = f" (+{len(issues) - 1} more)" if len(issues) > 1 else ""
        return FightCardMove(
            title=f"{first.title}{extra}",
            plain_english=first.detail,
            code_snippet=broken_line,
            damage_hp=damage_hp,
        )

    m = re.search(r":(\d+)", finding.location)
    snippet = "Baseline scan complete"
    if m and lines:
        ln_num = int(m.group(1))
        idx = max(0, min(len(lines) - 1, ln_num - 1))
        snippet = f"Line {ln_num}: {lines[idx].strip()}"
    return FightCardMove(
        title=finding.cwe,
        plain_english=finding.root_cause,
        code_snippet=snippet,
        damage_hp=damage_hp,
    )


def _build_blue_move_card(patch: PatchProposal, damage_hp: int) -> FightCardMove:
    added_lines: list[str] = []
    for raw in patch.unified_diff.splitlines():
        if raw.startswith("+") and not raw.startswith("+++"):
            cleaned = raw[1:].strip()
            if cleaned and cleaned != "import os" and not cleaned.startswith("#"):
                added_lines.append(f"+ {cleaned}")

    snippet = "\n".join(added_lines[:2]) if added_lines else "Verified clean code structure."
    return FightCardMove(
        title="Live Patch Applied",
        plain_english=patch.explanation,
        code_snippet=snippet,
        damage_hp=damage_hp,
    )


class ArenaOrchestrator:
    """Runs a continuous, non-stop brawl across all files in a GitHub repository until K.O."""

    def __init__(self) -> None:
        self.sandbox = DaytonaSandboxRunner()
        self.agents = ArenaAgentService()
        self.alook = AlookBridge()
        self.clients: set[WebSocket] = set()
        self._run_lock = asyncio.Lock()
        self._stop_requested = False
        self._event_seq = 0

        self.red_score = 0
        self.blue_score = 0

        self.leaders: dict[str, SpectatorLeader] = {
            "alook_scout": SpectatorLeader(
                name="alook_scout", points=1250, wins=2, rounds_played=2, streak=2, source="alook"
            ),
            "daytona_dev": SpectatorLeader(
                name="daytona_dev", points=1100, wins=1, rounds_played=2, streak=1, source="arena"
            ),
            "nosana_gpu": SpectatorLeader(
                name="nosana_gpu", points=950, wins=1, rounds_played=2, streak=0, source="arena"
            ),
        }

        self.target_mode: str = "github"
        self.github_url: str = STARTER_GITHUB_URL
        self.repo_label: str = STARTER_REPO_LABEL
        self.cached_repo_files: list[RepoFileCandidate] = [
            RepoFileCandidate(
                rel_path="models/user_model.py",
                code=STARTER_VAMPI_USER_MODEL,
                issues=scan_source(STARTER_VAMPI_USER_MODEL, "models/user_model.py"),
            ),
            RepoFileCandidate(
                rel_path="config.py",
                code=STARTER_VAMPI_CONFIG,
                issues=scan_source(STARTER_VAMPI_CONFIG, "config.py"),
            ),
            RepoFileCandidate(
                rel_path="app.py",
                code=STARTER_VAMPI_APP,
                issues=scan_source(STARTER_VAMPI_APP, "app.py"),
            ),
            RepoFileCandidate(
                rel_path="api_views/users.py",
                code=STARTER_VAMPI_AUTH_VIEWS,
                issues=scan_source(STARTER_VAMPI_AUTH_VIEWS, "api_views/users.py"),
            ),
        ]
        self.file_statuses: dict[str, str] = {f.rel_path: "queued" for f in self.cached_repo_files}
        self.file_step: int = 1
        self.total_files_in_brawl: int = len(self.cached_repo_files)
        self.selected_file: str = self.cached_repo_files[0].rel_path
        self.original_github_code: str = self.cached_repo_files[0].code
        self.challenge: ChallengeSpec = get_challenge("round1_ledger")

        self.phase: PhaseType = "BETTING"
        self.posture: PostureType = "BASELINE"
        self.red_move: FightCardMove | None = None
        self.blue_move: FightCardMove | None = None
        self.red_hp: int = 100
        self.blue_hp: int = 100
        self.preset_constraints: list[str] = _build_constraints_for_code(self.original_github_code)
        self.active_constraint: str = self.preset_constraints[0]
        self.constraint_author: str = "Standard Rule"
        self.user_overrode_constraint: bool = False
        self.current_code: str = self.original_github_code
        self.finding: AuditFinding | None = None
        self.patch: PatchProposal | None = None
        self.verification: VerificationReport | None = None
        self.winner: str | None = None
        self.win_reason: str | None = None
        self.bets: list[BetEntry] = []
        self.logs: list[TerminalEvent] = []
        self.fighter_callout: str = (
            f"Loaded {self.repo_label} ({len(self.cached_repo_files)} files queued) — Hit FIGHT for a continuous brawl to K.O.!"
        )

        self._log(
            "ARENA",
            "info",
            f"🥊 Continuous Brawl ready on {self.repo_label}! Bots will fight non-stop across the repo until K.O.!",
        )

    def _log(self, source: str, level: str, message: str) -> None:
        self._event_seq += 1
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self.logs.append(
            TerminalEvent(
                id=self._event_seq,
                timestamp=stamp,
                source=source,  # type: ignore[arg-type]
                level=level,  # type: ignore[arg-type]
                message=message,
            )
        )
        self.logs = self.logs[-90:]

    @property
    def active_original_code(self) -> str:
        return self.original_github_code if self.target_mode == "github" else self.challenge.source_code

    def snapshot(self) -> ArenaState:
        sorted_leaders = sorted(
            self.leaders.values(),
            key=lambda x: (x.points, x.wins, x.streak),
            reverse=True,
        )
        challenge_summaries = [
            ChallengeSummary(
                id=c.id,
                round_number=c.round_number,
                title=c.title,
                subtitle=c.subtitle,
                cwe=c.cwe,
                severity=c.severity,
                preset_constraints=c.preset_constraints,
            )
            for c in list_challenges()
        ]
        repo_summaries = [
            RepoFileSummary(
                rel_path=f.rel_path,
                issue_count=len(f.issues),
                cwe_summary=f.cwe_summary,
                status=self.file_statuses.get(f.rel_path, "queued"),  # type: ignore[arg-type]
            )
            for f in self.cached_repo_files
        ]
        samples = [SampleGitHubRepo(label=s["label"], url=s["url"]) for s in SAMPLE_GITHUB_TARGETS]

        return ArenaState(
            target_mode=self.target_mode,  # type: ignore[arg-type]
            github_url=self.github_url,
            repo_label=self.repo_label,
            selected_file=self.selected_file,
            file_step=self.file_step,
            total_files_in_brawl=self.total_files_in_brawl,
            repo_files=repo_summaries,
            sample_repos=samples,
            preset_constraints=self.preset_constraints,
            challenge_id=self.challenge.id,
            round_counter=1,
            phase=self.phase,
            posture=self.posture,
            fighter_callout=self.fighter_callout,
            red_move=self.red_move,
            blue_move=self.blue_move,
            red_score=self.red_score,
            blue_score=self.blue_score,
            red_hp=self.red_hp,
            blue_hp=self.blue_hp,
            active_constraint=self.active_constraint,
            constraint_author=self.constraint_author,
            user_overrode_constraint=self.user_overrode_constraint,
            original_code=self.active_original_code,
            current_code=self.current_code,
            finding=self.finding,
            patch=self.patch,
            verification=self.verification,
            winner=self.winner,  # type: ignore[arg-type]
            win_reason=self.win_reason,
            bets=self.bets,
            leaderboard=sorted_leaders,
            logs=self.logs,
            alook_feed=self.alook.feed,
            challenges=challenge_summaries,
            sponsors=SponsorStatus(
                daytona=self.sandbox.status_label,
                qwen_cloud=self.agents.qwen_status,
                nosana=self.agents.nosana_status,
                alook_room_url=self.alook.room_invite_url,
                alook_webhook_active=self.alook.webhook_active,
            ),
        )

    async def broadcast_state(self) -> None:
        if not self.clients:
            return
        payload = self.snapshot().model_dump()
        stale: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.clients.discard(ws)

    def _ensure_leader(self, name: str, source: str = "arena") -> SpectatorLeader:
        key = name.strip()
        if key not in self.leaders:
            self.leaders[key] = SpectatorLeader(
                name=key,
                points=1000,
                wins=0,
                rounds_played=0,
                streak=0,
                source=source,
            )
        return self.leaders[key]

    def reset_match_state(self) -> None:
        self._stop_requested = False
        self.phase = "BETTING"
        self.posture = "BASELINE"
        self.red_hp = 100
        self.blue_hp = 100
        self.file_statuses = {f.rel_path: "queued" for f in self.cached_repo_files}
        if self.target_mode == "github" and self.cached_repo_files:
            self.selected_file = self.cached_repo_files[0].rel_path
            self.original_github_code = self.cached_repo_files[0].code
            self.preset_constraints = _build_constraints_for_code(self.original_github_code)
            self.file_step = 1
            self.total_files_in_brawl = len(self._get_github_brawl_queue())
        else:
            self.preset_constraints = list(self.challenge.preset_constraints)
            self.file_step = 1
            self.total_files_in_brawl = 1

        self.active_constraint = self.preset_constraints[0]
        self.constraint_author = "Standard Rule"
        self.user_overrode_constraint = False
        self.current_code = self.active_original_code
        self.red_move = None
        self.blue_move = None
        self.finding = None
        self.patch = None
        self.verification = None
        self.winner = None
        self.win_reason = None
        self.bets = []
        self.fighter_callout = (
            f"Ready: {self.repo_label} ({self.total_files_in_brawl} files queued) — Hit FIGHT for a non-stop brawl!"
        )

    # Compatibility alias used by existing tests
    def reset_round_state(self, increment_round: bool = False, advance_file: bool = False) -> None:
        self.reset_match_state()

    def _get_github_brawl_queue(self) -> list[RepoFileCandidate]:
        buggy = [f for f in self.cached_repo_files if len(f.issues) > 0]
        if buggy:
            return buggy[:6]
        return self.cached_repo_files[:3]

    async def load_github_repo(self, url: str) -> ArenaState:
        if self._run_lock.locked():
            self._stop_requested = True
            await asyncio.sleep(0.2)

        self._log("ARENA", "info", f"🌐 Cloning & scanning GitHub repo: {url} ...")
        self.fighter_callout = "Cloning & scanning GitHub repository..."
        await self.broadcast_state()

        try:
            loaded = await asyncio.to_thread(lambda: asyncio.run(load_github_target(url)))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to load GitHub link: {exc}") from exc

        self.target_mode = "github"
        self.github_url = loaded.repo_url
        self.repo_label = loaded.repo_label
        self.cached_repo_files = loaded.candidate_files
        self.reset_match_state()

        self._log(
            "ARENA",
            "success",
            f"✅ Loaded {self.repo_label}: {self.total_files_in_brawl} file(s) queued for continuous brawl!",
        )
        await self.alook.broadcast(
            "github_loaded",
            f"🎯 Loaded GitHub repo {self.repo_label} ({self.total_files_in_brawl} files queued for non-stop fight)!",
        )
        await self.broadcast_state()
        return self.snapshot()

    async def select_repo_file(self, file_path: str) -> ArenaState:
        for cand in self.cached_repo_files:
            if cand.rel_path == file_path:
                self.selected_file = cand.rel_path
                self.original_github_code = cand.code
                self.current_code = cand.code
                self.preset_constraints = _build_constraints_for_code(cand.code)
                self._log("ARENA", "info", f"📂 Inspecting `{cand.rel_path}`.")
                await self.broadcast_state()
                return self.snapshot()
        raise HTTPException(status_code=404, detail=f"File '{file_path}' not found.")

    async def select_challenge(self, challenge_id: str) -> ArenaState:
        if self._run_lock.locked():
            raise HTTPException(status_code=409, detail="Fight in progress.")
        self.target_mode = "challenge"
        self.challenge = get_challenge(challenge_id)
        self.reset_match_state()
        await self.broadcast_state()
        return self.snapshot()

    async def place_bet(self, req: BetRequest) -> ArenaState:
        """Allow betting both before AND live mid-fight (resets only if previous match already ended)."""
        if self.phase == "SETTLED" and not self._run_lock.locked():
            self.reset_match_state()

        leader = self._ensure_leader(req.spectator, req.source)
        wager = min(req.wager, max(10, leader.points))

        self.bets = [b for b in self.bets if b.spectator.lower() != req.spectator.strip().lower()]
        entry = BetEntry(
            spectator=req.spectator.strip(),
            side=req.side,
            wager=wager,
            source=req.source,
        )
        self.bets.append(entry)
        live_tag = "LIVE IN-PLAY " if self._run_lock.locked() else ""
        self.fighter_callout = f"💰 {live_tag}@{entry.spectator} bet {entry.wager} pts on {entry.side} BOT!"
        self._log(
            "ALOOK" if req.source == "alook" else "ARENA",
            "info",
            f"💰 {live_tag}{entry.spectator} wagered {entry.wager} pts on {entry.side} BOT ({req.source}).",
        )
        await self.alook.broadcast("bet_placed", f"💰 {live_tag}{entry.spectator} bet {entry.wager} pts on {entry.side} BOT!")
        await self.broadcast_state()
        return self.snapshot()

    async def set_constraint(self, req: ConstraintRequest) -> ArenaState:
        """Allow spectators to throw handicaps both before AND live mid-brawl!"""
        if self.phase == "SETTLED" and not self._run_lock.locked():
            self.reset_match_state()

        self.active_constraint = req.constraint.strip()
        self.constraint_author = req.author.strip()
        self.user_overrode_constraint = True
        self.fighter_callout = f"⚡ LIVE CURVEBALL from {self.constraint_author}: “{self.active_constraint}”"
        self._log(
            "ALOOK" if req.source == "alook" else "ARENA",
            "warn",
            f"⚡ Live rule thrown by {self.constraint_author}: \"{self.active_constraint}\"",
        )
        await self.alook.broadcast(
            "constraint_injected",
            f"⚡ {self.constraint_author} threw live handicap: \"{self.active_constraint}\"",
        )
        await self.broadcast_state()
        return self.snapshot()

    async def stop_battle(self) -> ArenaState:
        self._stop_requested = True
        self.fighter_callout = "⏸️ Stopping brawl after current check..."
        await self.broadcast_state()
        return self.snapshot()

    async def execute_battle(self, pace_seconds: float = 2.2) -> ArenaState:
        if self._run_lock.locked():
            raise HTTPException(status_code=409, detail="Fight already running!")

        async with self._run_lock:
            if self.phase == "SETTLED":
                # Keep any bets/handicap? Reset fresh for a brand-new continuous brawl
                self.reset_match_state()

            self._stop_requested = False
            self.red_hp = 100
            self.blue_hp = 100
            self.winner = None
            self.win_reason = None

            if not self.bets:
                self.bets = [
                    BetEntry(spectator="alook_scout", side="BLUE", wager=150, source="alook"),
                    BetEntry(spectator="nosana_gpu", side="RED", wager=120, source="arena"),
                ]

            if self.target_mode == "challenge":
                return await self._run_single_challenge_match(pace_seconds)

            # ================ CONTINUOUS MULTI-FILE GITHUB BRAWL ================
            queue = self._get_github_brawl_queue()
            self.total_files_in_brawl = len(queue)
            self.file_statuses = {f.rel_path: "queued" for f in self.cached_repo_files}

            self._log(
                "ARENA",
                "info",
                f"🔔 CONTINUOUS BRAWL STARTED on {self.repo_label} ({len(queue)} files)! Fighting non-stop until K.O.!",
            )

            fixed_count = 0
            failed_count = 0

            for idx, cand in enumerate(queue):
                if self._stop_requested or self.red_hp <= 0 or self.blue_hp <= 0:
                    break

                is_last_file = idx == len(queue) - 1
                self.file_step = idx + 1
                self.selected_file = cand.rel_path
                self.original_github_code = cand.code
                self.current_code = cand.code
                self.preset_constraints = _build_constraints_for_code(cand.code)
                self.file_statuses[cand.rel_path] = "fighting"

                # Unless spectator threw a custom rule, apply natural repo-specific security standards
                # (e.g. config files enforce fail-closed secret loading so matches have real back-and-forth swings!)
                if not self.user_overrode_constraint:
                    if "config" in cand.rel_path.lower():
                        self.active_constraint = self.preset_constraints[1]
                        self.constraint_author = "Security Standard"
                    else:
                        self.active_constraint = self.preset_constraints[0]
                        self.constraint_author = "Standard Rule"

                # --- BEAT 1: RED SCANS & STRIKES ---
                self.phase = "RED_AUDIT"
                self.posture = "BASELINE"
                self.blue_move = None
                self.verification = None
                self.fighter_callout = (
                    f"[{self.file_step}/{len(queue)}] RED scans `{cand.rel_path}` in Daytona..."
                )
                await self.broadcast_state()

                baseline = await asyncio.to_thread(
                    self.sandbox.verify_github_file,
                    filename=cand.rel_path,
                    original_code=cand.code,
                    candidate_code=cand.code,
                    active_constraint=self.active_constraint,
                )
                self.finding = await self.agents.run_red_github_audit(
                    repo_label=self.repo_label,
                    file_path=cand.rel_path,
                    source_code=cand.code,
                    policy_violations=baseline.policy_violations,
                )

                self.posture = "FINDING_FLAGGED"
                red_poke = 20 if baseline.policy_violations else 10
                self.blue_hp = max(8, self.blue_hp - red_poke)
                self.red_move = _build_red_move_card(
                    original_code=cand.code,
                    file_path=cand.rel_path,
                    finding=self.finding,
                    damage_hp=red_poke,
                )
                self.fighter_callout = (
                    f"💥 [{cand.rel_path}] RED JABS (-{red_poke} HP): {self.red_move.title}!"
                )
                self._log(
                    "RED_AUDITOR",
                    "error",
                    f"💥 [{cand.rel_path}] Red found {self.red_move.title} (-{red_poke} HP to Blue)",
                )
                await self.broadcast_state()
                if pace_seconds > 0:
                    await asyncio.sleep(pace_seconds)
                if self._stop_requested:
                    break

                # --- BEAT 2: BLUE REWRITES CODE ---
                self.phase = "BLUE_PATCH"
                self.posture = "REMEDIATING"
                self.fighter_callout = f"🛡️ [{cand.rel_path}] BLUE writes a live patch to block the bug..."
                await self.broadcast_state()

                self.patch = await self.agents.run_blue_github_patcher(
                    file_path=cand.rel_path,
                    source_code=cand.code,
                    finding=self.finding,
                    active_constraint=self.active_constraint,
                )
                self.current_code = self.patch.patched_code
                self.blue_move = _build_blue_move_card(self.patch, damage_hp=36)
                self.fighter_callout = f"⚡ [{cand.rel_path}] BLUE throws counter-patch ({self.patch.line_count} lines)!"
                await self.broadcast_state()
                if pace_seconds > 0:
                    await asyncio.sleep(pace_seconds * 0.9)
                if self._stop_requested:
                    break

                # --- BEAT 3: DAYTONA REFEREE DECIDES EXCHANGE ---
                self.phase = "VERIFY"
                self.fighter_callout = f"🤖 [{cand.rel_path}] Daytona Referee testing patch in sandbox..."
                await self.broadcast_state()

                verify_res = await asyncio.to_thread(
                    self.sandbox.verify_github_file,
                    filename=cand.rel_path,
                    original_code=cand.code,
                    candidate_code=self.patch.patched_code,
                    active_constraint=self.active_constraint,
                )
                self.verification = VerificationReport(
                    pytest_passed=verify_res.pytest_passed,
                    pytest_output=verify_res.pytest_output,
                    policy_passed=verify_res.policy_passed,
                    policy_violations=verify_res.policy_violations,
                    constraint_passed=verify_res.constraint_passed,
                    constraint_note=verify_res.constraint_note,
                    sandbox_mode=verify_res.sandbox_mode,
                    sandbox_id=verify_res.sandbox_id,
                    duration_ms=verify_res.duration_ms,
                )

                exchange_won_by_blue = (
                    verify_res.pytest_passed
                    and verify_res.policy_passed
                    and verify_res.constraint_passed
                )

                if exchange_won_by_blue:
                    fixed_count += 1
                    self.file_statuses[cand.rel_path] = "fixed"
                    hit_dmg = self.red_hp if is_last_file else 38
                    self.red_hp = max(0, self.red_hp - hit_dmg)
                    self.blue_hp = min(100, self.blue_hp + 8)
                    self.blue_move.damage_hp = hit_dmg
                    self.fighter_callout = (
                        f"✅ `{cand.rel_path}` FIXED! Blue lands -{hit_dmg} HP combo on Red!"
                    )
                    self._log(
                        "DAYTONA",
                        "success",
                        f"[{verify_res.sandbox_id}] `{cand.rel_path}` SECURED -> Blue hits Red for -{hit_dmg} HP!",
                    )
                else:
                    failed_count += 1
                    self.file_statuses[cand.rel_path] = "failed"
                    fail_why = (
                        verify_res.constraint_note
                        if not verify_res.constraint_passed
                        else "security bug survived or syntax broke"
                    )
                    punish_dmg = self.blue_hp if is_last_file else 36
                    self.blue_hp = max(0, self.blue_hp - punish_dmg)
                    self.fighter_callout = (
                        f"🔥 `{cand.rel_path}` PATCH REJECTED! Red punishes Blue (-{punish_dmg} HP): {fail_why}"
                    )
                    self._log(
                        "DAYTONA",
                        "error",
                        f"[{verify_res.sandbox_id}] `{cand.rel_path}` FAILED ({fail_why}) -> Red hits Blue for -{punish_dmg} HP!",
                    )

                await self.broadcast_state()
                if pace_seconds > 0 and self.red_hp > 0 and self.blue_hp > 0 and not is_last_file:
                    await asyncio.sleep(pace_seconds * 0.85)

            # ================ END OF CONTINUOUS BRAWL ================
            if self._stop_requested:
                self.phase = "BETTING"
                self.fighter_callout = "⏸️ Brawl stopped. Ready to load a repo or fight again!"
                await self.broadcast_state()
                return self.snapshot()

            self.phase = "SETTLED"
            if self.red_hp <= 0 or (self.blue_hp >= self.red_hp and fixed_count >= failed_count):
                self.winner = "BLUE"
                self.red_hp = 0
                self.posture = "HARDENED"
                self.blue_score += 1
                self.win_reason = (
                    f"Blue Bot survived the continuous repo brawl, securing {fixed_count}/{len(queue)} file(s) in Daytona!"
                )
                self.fighter_callout = f"🏆 K.O.!! BLUE BOT WINS THE REPO BRAWL ({fixed_count}/{len(queue)} files secured)!"
            else:
                self.winner = "RED"
                self.blue_hp = 0
                self.posture = "POLICY_FAILED"
                self.red_score += 1
                self.win_reason = (
                    f"Red Bot overwhelmed Blue across {self.repo_label} ({failed_count} failed patch check(s))!"
                )
                self.fighter_callout = f"🔥 K.O.!! RED BOT KNOCKS OUT BLUE BOT ON {self.repo_label}!"

            self._settle_bets(self.winner)
            self._log("ARENA", "success", f"🏆 {self.fighter_callout}")
            await self.alook.broadcast(
                "match_settled",
                f"🏆 {self.fighter_callout}",
                metadata={"winner": self.winner, "repo": self.repo_label},
            )
            await self.broadcast_state()
            return self.snapshot()

    async def _run_single_challenge_match(self, pace_seconds: float) -> ArenaState:
        """Single-service flow used by built-in challenge tests."""
        self.phase = "RED_AUDIT"
        baseline = await asyncio.to_thread(
            self.sandbox.verify_bundle,
            original_code=self.challenge.source_code,
            service_code=self.challenge.source_code,
            functional_test_code=self.challenge.functional_test_code,
            audit_policy_code=self.challenge.audit_policy_code,
            active_constraint=self.active_constraint,
        )
        self.finding = await self.agents.run_red_static_audit(self.challenge, baseline.policy_violations)
        self.posture = "FINDING_FLAGGED"
        self.blue_hp = 55
        await self.broadcast_state()
        if pace_seconds > 0:
            await asyncio.sleep(pace_seconds)

        self.phase = "BLUE_PATCH"
        self.posture = "REMEDIATING"
        self.patch = await self.agents.run_blue_patcher(self.challenge, self.finding, self.active_constraint)
        self.current_code = self.patch.patched_code
        await self.broadcast_state()
        if pace_seconds > 0:
            await asyncio.sleep(pace_seconds)

        self.phase = "VERIFY"
        verify_res = await asyncio.to_thread(
            self.sandbox.verify_bundle,
            original_code=self.challenge.source_code,
            service_code=self.patch.patched_code,
            functional_test_code=self.challenge.functional_test_code,
            audit_policy_code=self.challenge.audit_policy_code,
            active_constraint=self.active_constraint,
        )
        self.verification = VerificationReport(
            pytest_passed=verify_res.pytest_passed,
            pytest_output=verify_res.pytest_output,
            policy_passed=verify_res.policy_passed,
            policy_violations=verify_res.policy_violations,
            constraint_passed=verify_res.constraint_passed,
            constraint_note=verify_res.constraint_note,
            sandbox_mode=verify_res.sandbox_mode,
            sandbox_id=verify_res.sandbox_id,
            duration_ms=verify_res.duration_ms,
        )

        self.phase = "SETTLED"
        if verify_res.pytest_passed and verify_res.policy_passed and verify_res.constraint_passed:
            self.winner = "BLUE"
            self.posture = "HARDENED"
            self.blue_score += 1
            self.red_hp = 0
            self.win_reason = "Blue Bot passed all Daytona checks!"
        else:
            self.winner = "RED"
            self.posture = "POLICY_FAILED"
            self.red_score += 1
            self.blue_hp = 0
            self.win_reason = f"Red Bot wins — {verify_res.constraint_note}"

        self._settle_bets(self.winner)
        await self.broadcast_state()
        return self.snapshot()

    def _settle_bets(self, winning_side: str) -> None:
        for bet in self.bets:
            leader = self._ensure_leader(bet.spectator, bet.source)
            leader.rounds_played += 1
            if bet.side == winning_side:
                bet.payout = bet.wager
                leader.points += bet.wager
                leader.wins += 1
                leader.streak += 1
            else:
                bet.payout = -bet.wager
                leader.points = max(50, leader.points - bet.wager)
                leader.streak = 0


orchestrator = ArenaOrchestrator()


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "bet-on-the-bot-arena"}


@app.get("/api/state", response_model=ArenaState)
async def get_state() -> ArenaState:
    return orchestrator.snapshot()


@app.post("/api/github/load", response_model=ArenaState)
async def load_github_endpoint(req: LoadGitHubRequest) -> ArenaState:
    return await orchestrator.load_github_repo(req.url)


@app.post("/api/github/select-file", response_model=ArenaState)
async def select_repo_file_endpoint(req: SelectRepoFileRequest) -> ArenaState:
    return await orchestrator.select_repo_file(req.file_path)


@app.post("/api/challenge", response_model=ArenaState)
async def select_challenge(req: SelectChallengeRequest) -> ArenaState:
    try:
        return await orchestrator.select_challenge(req.challenge_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/bets", response_model=ArenaState)
async def place_bet(req: BetRequest) -> ArenaState:
    return await orchestrator.place_bet(req)


@app.post("/api/constraints", response_model=ArenaState)
async def set_constraint(req: ConstraintRequest) -> ArenaState:
    return await orchestrator.set_constraint(req)


@app.post("/api/start", response_model=ArenaState)
async def start_round(fast: bool = False) -> ArenaState:
    return await orchestrator.execute_battle(pace_seconds=0.0 if fast else 2.2)


@app.post("/api/stop", response_model=ArenaState)
async def stop_brawl() -> ArenaState:
    return await orchestrator.stop_battle()


@app.post("/api/reset", response_model=ArenaState)
async def reset_round() -> ArenaState:
    if orchestrator._run_lock.locked():
        await orchestrator.stop_battle()
        return orchestrator.snapshot()
    orchestrator.reset_match_state()
    orchestrator._log("ARENA", "info", "🔄 Match reset to 100 HP! Ready for a continuous brawl!")
    await orchestrator.broadcast_state()
    return orchestrator.snapshot()


@app.post("/api/alook/event", response_model=ArenaState)
async def alook_inbound(event: AlookInboundEvent) -> ArenaState:
    if event.action == "bet" and event.side:
        return await orchestrator.place_bet(
            BetRequest(spectator=event.sender, side=event.side, wager=event.wager, source="alook")
        )
    if event.action == "constraint" and event.text.strip():
        return await orchestrator.set_constraint(
            ConstraintRequest(author=event.sender, constraint=event.text.strip(), source="alook")
        )

    msg = f"💬 @{event.sender} (Alook): {event.text.strip() or 'Cheering ringside!'}"
    orchestrator.alook.record(msg)
    orchestrator._log("ALOOK", "info", msg)
    await orchestrator.broadcast_state()
    return orchestrator.snapshot()


@app.websocket("/ws")
async def arena_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    orchestrator.clients.add(websocket)
    try:
        await websocket.send_json(orchestrator.snapshot().model_dump())
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        orchestrator.clients.discard(websocket)
    except Exception:
        orchestrator.clients.discard(websocket)
