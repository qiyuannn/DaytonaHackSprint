"""Pydantic data models for Bet-on-the-Bot Continuous Fighting Arena."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

PhaseType = Literal["IDLE", "BETTING", "RED_AUDIT", "BLUE_PATCH", "VERIFY", "SETTLED"]
PostureType = Literal["BASELINE", "FINDING_FLAGGED", "REMEDIATING", "HARDENED", "POLICY_FAILED"]
BetSide = Literal["RED", "BLUE"]


class LoadGitHubRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=400)


class SelectRepoFileRequest(BaseModel):
    file_path: str = Field(..., min_length=1, max_length=260)


class BetRequest(BaseModel):
    spectator: str = Field(..., min_length=1, max_length=32)
    side: BetSide
    wager: int = Field(default=100, ge=10, le=1000)
    source: Literal["arena", "alook"] = "arena"


class ConstraintRequest(BaseModel):
    author: str = Field(default="Spectator", min_length=1, max_length=32)
    constraint: str = Field(..., min_length=3, max_length=180)
    source: Literal["arena", "alook"] = "arena"


class SelectChallengeRequest(BaseModel):
    challenge_id: str


class AlookInboundEvent(BaseModel):
    sender: str = Field(default="alook-agent", max_length=40)
    action: Literal["bet", "constraint", "comment"] = "comment"
    side: BetSide | None = None
    wager: int = 100
    text: str = ""


class BetEntry(BaseModel):
    spectator: str
    side: BetSide
    wager: int
    source: str
    payout: int | None = None


class SpectatorLeader(BaseModel):
    name: str
    points: int
    wins: int
    rounds_played: int
    streak: int
    source: str = "arena"


class AuditFinding(BaseModel):
    cwe: str
    severity: str
    location: str
    summary: str
    root_cause: str
    remediation_plan: str
    policy_violations: list[str] = Field(default_factory=list)
    model_used: str = "nosana-auditor"


class PatchProposal(BaseModel):
    patched_code: str
    unified_diff: str
    explanation: str
    model_used: str = "qwen-plus"
    line_count: int = 0


class FightCardMove(BaseModel):
    title: str
    plain_english: str
    code_snippet: str
    damage_hp: int


class VerificationReport(BaseModel):
    pytest_passed: bool
    pytest_output: str
    policy_passed: bool
    policy_violations: list[str]
    constraint_passed: bool
    constraint_note: str
    sandbox_mode: str
    sandbox_id: str
    duration_ms: int


class TerminalEvent(BaseModel):
    id: int
    timestamp: str
    source: Literal["DAYTONA", "RED_AUDITOR", "BLUE_DEFENDER", "ALOOK", "ARENA"]
    level: Literal["info", "warn", "success", "error"] = "info"
    message: str


class SponsorStatus(BaseModel):
    daytona: str
    qwen_cloud: str
    nosana: str
    alook_room_url: str
    alook_webhook_active: bool


class RepoFileSummary(BaseModel):
    rel_path: str
    issue_count: int
    cwe_summary: str
    status: Literal["queued", "fighting", "fixed", "failed"] = "queued"


class SampleGitHubRepo(BaseModel):
    label: str
    url: str


class ChallengeSummary(BaseModel):
    id: str
    round_number: int
    title: str
    subtitle: str
    cwe: str
    severity: str
    preset_constraints: list[str]


class ArenaState(BaseModel):
    target_mode: Literal["github", "challenge"] = "github"
    github_url: str = ""
    repo_label: str = ""
    selected_file: str = ""
    file_step: int = 1
    total_files_in_brawl: int = 1
    repo_files: list[RepoFileSummary] = Field(default_factory=list)
    sample_repos: list[SampleGitHubRepo] = Field(default_factory=list)
    preset_constraints: list[str] = Field(default_factory=list)

    challenge_id: str
    round_counter: int = 1
    phase: PhaseType
    posture: PostureType
    fighter_callout: str = "Paste a GitHub link & hit FIGHT for a non-stop brawl!"
    red_move: FightCardMove | None = None
    blue_move: FightCardMove | None = None
    red_score: int
    blue_score: int
    red_hp: int
    blue_hp: int
    active_constraint: str
    constraint_author: str
    user_overrode_constraint: bool = False
    original_code: str
    current_code: str
    finding: AuditFinding | None = None
    patch: PatchProposal | None = None
    verification: VerificationReport | None = None
    winner: BetSide | None = None
    win_reason: str | None = None
    bets: list[BetEntry] = Field(default_factory=list)
    leaderboard: list[SpectatorLeader] = Field(default_factory=list)
    logs: list[TerminalEvent] = Field(default_factory=list)
    alook_feed: list[str] = Field(default_factory=list)
    challenges: list[ChallengeSummary] = Field(default_factory=list)
    sponsors: SponsorStatus
