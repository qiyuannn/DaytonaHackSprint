import { useEffect, useMemo, useRef, useState } from 'react'
import {
  CheckCircle2,
  Code2,
  Cpu,
  ExternalLink,
  FileCode,
  Flame,
  FolderGit2,
  Lock,
  MessageSquare,
  Send,
  Sparkles,
  Swords,
  Terminal,
  Trophy,
  Users,
  XCircle,
  Zap,
} from 'lucide-react'
import FightingRing from './FightingRing'

const SOURCE_STYLES = {
  DAYTONA: 'text-violet-300 bg-violet-500/15 border-violet-500/30',
  RED_AUDITOR: 'text-rose-300 bg-rose-500/15 border-rose-500/30',
  BLUE_DEFENDER: 'text-cyan-300 bg-cyan-500/15 border-cyan-500/30',
  ALOOK: 'text-amber-300 bg-amber-500/15 border-amber-500/30',
  ARENA: 'text-emerald-300 bg-emerald-500/15 border-emerald-500/30',
}

export default function App() {
  const [arena, setArena] = useState(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [busy, setBusy] = useState(false)
  const [loadingRepo, setLoadingRepo] = useState(false)
  const [errorToast, setErrorToast] = useState('')

  // GitHub link input
  const [githubInput, setGithubInput] = useState('https://github.com/erev0s/VAmPI')

  // Spectator controls
  const [spectatorName, setSpectatorName] = useState('judge_sg')
  const [wager, setWager] = useState(150)
  const [customConstraint, setCustomConstraint] = useState('')
  const [alookChatInput, setAlookChatInput] = useState('')
  const [activeProofTab, setActiveProofTab] = useState('diff') // 'diff' | 'code' | 'logs'

  const logEndRef = useRef(null)

  useEffect(() => {
    let ws
    let retryTimer

    const fetchInitial = async () => {
      try {
        const res = await fetch('/api/state')
        if (res.ok) {
          const data = await res.json()
          setArena(data)
          if (data.github_url) setGithubInput(data.github_url)
        }
      } catch {
        // booting
      }
    }

    const connectWs = () => {
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
      ws = new WebSocket(`${proto}://${window.location.host}/ws`)
      ws.onopen = () => setWsConnected(true)
      ws.onmessage = (ev) => {
        try {
          setArena(JSON.parse(ev.data))
        } catch {
          // ignore
        }
      }
      ws.onclose = () => {
        setWsConnected(false)
        retryTimer = setTimeout(connectWs, 1500)
      }
    }

    fetchInitial()
    connectWs()
    return () => {
      clearTimeout(retryTimer)
      if (ws) ws.close()
    }
  }, [])

  useEffect(() => {
    if (arena?.patch?.unified_diff && arena.phase !== 'BETTING') {
      setActiveProofTab('diff')
    } else if (arena?.phase === 'BETTING') {
      setActiveProofTab('code')
    }
  }, [arena?.phase, arena?.patch?.unified_diff])

  useEffect(() => {
    logEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [arena?.logs?.length])

  const apiPost = async (url, body = {}) => {
    setErrorToast('')
    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const data = await res.json()
      if (!res.ok) {
        throw new Error(data?.detail || 'Request failed')
      }
      setArena(data)
      return data
    } catch (err) {
      setErrorToast(err.message || 'Action failed')
      return null
    }
  }

  const handleLoadGitHub = async (urlToLoad) => {
    const clean = (urlToLoad ?? githubInput).trim()
    if (!clean) return
    setGithubInput(clean)
    setLoadingRepo(true)
    await apiPost('/api/github/load', { url: clean })
    setLoadingRepo(false)
  }

  const handleSelectRepoFile = async (filePath) => {
    await apiPost('/api/github/select-file', { file_path: filePath })
  }

  const handleStartFight = async () => {
    setBusy(true)
    await apiPost('/api/start', {})
    setBusy(false)
  }

  const handleReset = async () => {
    await apiPost('/api/reset', {})
  }

  const handlePlaceBet = async (side) => {
    if (!spectatorName.trim()) {
      setErrorToast('Enter your nickname first!')
      return
    }
    await apiPost('/api/bets', {
      spectator: spectatorName.trim(),
      side,
      wager: Number(wager) || 100,
      source: 'arena',
    })
  }

  const handleApplyConstraint = async (constraintText) => {
    if (!constraintText.trim()) return
    await apiPost('/api/constraints', {
      author: spectatorName.trim() || 'Spectator',
      constraint: constraintText.trim(),
      source: 'arena',
    })
    setCustomConstraint('')
  }

  const handleSendAlookMessage = async (e) => {
    e.preventDefault()
    if (!alookChatInput.trim()) return
    const raw = alookChatInput.trim()
    setAlookChatInput('')

    if (raw.toLowerCase().startsWith('/red')) {
      await apiPost('/api/alook/event', {
        sender: spectatorName.trim() || 'alook_fan',
        action: 'bet',
        side: 'RED',
        wager: Number(wager) || 100,
      })
      return
    }
    if (raw.toLowerCase().startsWith('/blue')) {
      await apiPost('/api/alook/event', {
        sender: spectatorName.trim() || 'alook_fan',
        action: 'bet',
        side: 'BLUE',
        wager: Number(wager) || 100,
      })
      return
    }
    if (raw.toLowerCase().startsWith('/rule ')) {
      await apiPost('/api/alook/event', {
        sender: spectatorName.trim() || 'alook_fan',
        action: 'constraint',
        text: raw.slice(6),
      })
      return
    }
    await apiPost('/api/alook/event', {
      sender: spectatorName.trim() || 'alook_fan',
      action: 'comment',
      text: raw,
    })
  }

  const poolStats = useMemo(() => {
    const bets = arena?.bets || []
    const redTotal = bets.filter((b) => b.side === 'RED').reduce((acc, b) => acc + b.wager, 0)
    const blueTotal = bets.filter((b) => b.side === 'BLUE').reduce((acc, b) => acc + b.wager, 0)
    const sum = redTotal + blueTotal
    const redPct = sum > 0 ? Math.round((redTotal / sum) * 100) : 50
    return { redTotal, blueTotal, redPct, bluePct: 100 - redPct }
  }, [arena?.bets])

  if (!arena) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
        <div className="flex items-center gap-3 text-lg font-medium">
          <Cpu className="w-6 h-6 text-cyan-400 animate-spin" />
          Loading Bet-on-the-Bot Fighting Ring...
        </div>
      </div>
    )
  }

  const isRunning = ['RED_AUDIT', 'BLUE_PATCH', 'VERIFY'].includes(arena.phase)
  const canConfigure = arena.phase === 'BETTING' || arena.phase === 'SETTLED'

  return (
    <div className="min-h-screen flex flex-col text-slate-100">
      {/* ================= TOP HEADER ================= */}
      <header className="border-b border-slate-800/90 bg-slate-950/90 backdrop-blur sticky top-0 z-40">
        <div className="max-w-[1560px] mx-auto px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-rose-500 via-amber-400 to-cyan-500 p-[1.5px]">
              <div className="w-full h-full bg-slate-950 rounded-[10px] flex items-center justify-center">
                <Swords className="w-5 h-5 text-amber-300" />
              </div>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base sm:text-lg font-black tracking-tight bg-gradient-to-r from-rose-400 via-amber-200 to-cyan-400 bg-clip-text text-transparent">
                  BET-ON-THE-BOT
                </h1>
                <span
                  className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                    wsConnected
                      ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/30'
                      : 'bg-amber-500/10 text-amber-300 border-amber-500/30'
                  }`}
                >
                  <span className={`w-1.5 h-1.5 rounded-full ${wsConnected ? 'bg-emerald-400' : 'bg-amber-400'}`} />
                  {wsConnected ? 'LIVE' : 'SYNCING'}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">
                Paste any GitHub link → Bet on Red (Bug-Hunter) vs. Blue (Patch-Bot) → Verified in Daytona
              </p>
            </div>
          </div>

          {/* Sponsor Badges */}
          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
            <span className="px-2.5 py-1 rounded-lg bg-violet-500/10 border border-violet-500/30 text-violet-200 flex items-center gap-1">
              <Terminal className="w-3.5 h-3.5 text-violet-400" />
              {arena.sponsors.daytona}
            </span>
            <span className="px-2.5 py-1 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-200 flex items-center gap-1">
              <Flame className="w-3.5 h-3.5 text-rose-400" />
              {arena.sponsors.nosana}
            </span>
            <span className="px-2.5 py-1 rounded-lg bg-cyan-500/10 border border-cyan-500/30 text-cyan-200 flex items-center gap-1">
              <Sparkles className="w-3.5 h-3.5 text-cyan-400" />
              {arena.sponsors.qwen_cloud}
            </span>
            <a
              href={arena.sponsors.alook_room_url}
              target="_blank"
              rel="noreferrer"
              className="px-2.5 py-1 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-200 flex items-center gap-1 font-semibold transition"
            >
              <Users className="w-3.5 h-3.5 text-amber-400" />
              Alook Room
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>
      </header>

      {/* ================= GITHUB REPO INPUT BAR ================= */}
      <section className="border-b border-slate-800/80 bg-slate-900/75">
        <div className="max-w-[1560px] mx-auto px-4 py-3 space-y-2">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              handleLoadGitHub()
            }}
            className="flex flex-wrap sm:flex-nowrap items-center gap-2"
          >
            <div className="relative flex-1 min-w-[240px]">
              <FolderGit2 className="w-4 h-4 text-cyan-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                disabled={isRunning || loadingRepo}
                value={githubInput}
                onChange={(e) => setGithubInput(e.target.value)}
                placeholder="Paste any public GitHub repo or file link (e.g. https://github.com/owner/repo)..."
                className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-700 focus:border-cyan-400 focus:outline-none text-xs sm:text-sm text-slate-100 font-mono"
              />
            </div>
            <button
              type="submit"
              disabled={isRunning || loadingRepo}
              className="px-4 py-2 rounded-xl text-xs sm:text-sm font-bold bg-cyan-500 hover:bg-cyan-400 text-slate-950 transition cursor-pointer disabled:opacity-50 shrink-0"
            >
              {loadingRepo ? 'Cloning & Scanning...' : 'Load GitHub Repo'}
            </button>
          </form>

          {/* Sample GitHub Links + Scanned Repo Files */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] text-slate-400 font-semibold">Try a real GitHub repo:</span>
              {arena.sample_repos.map((s) => (
                <button
                  key={s.url}
                  disabled={isRunning || loadingRepo}
                  onClick={() => handleLoadGitHub(s.url)}
                  className="px-2.5 py-1 rounded-lg bg-slate-950 hover:bg-slate-800 border border-slate-700 text-[11px] text-slate-300 cursor-pointer transition disabled:opacity-40"
                >
                  {s.label}
                </button>
              ))}
            </div>

            {errorToast && (
              <span className="text-xs text-rose-300 bg-rose-500/15 border border-rose-500/40 px-2.5 py-1 rounded-lg">
                {errorToast}
              </span>
            )}
          </div>

          {/* Discovered Files inside the Loaded GitHub Repo */}
          {arena.repo_files?.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1">
              <span className="text-[11px] text-amber-300 font-semibold flex items-center gap-1">
                <FileCode className="w-3.5 h-3.5" /> Scanned files in {arena.repo_label}:
              </span>
              {arena.repo_files.map((f) => {
                const active = f.rel_path === arena.selected_file
                return (
                  <button
                    key={f.rel_path}
                    disabled={isRunning}
                    onClick={() => handleSelectRepoFile(f.rel_path)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-mono border transition cursor-pointer disabled:opacity-40 ${
                      active
                        ? 'bg-amber-400 text-slate-950 border-amber-300 font-bold'
                        : 'bg-slate-950 text-slate-300 border-slate-800 hover:border-slate-600'
                    }`}
                    title={f.cwe_summary}
                  >
                    {f.rel_path}{' '}
                    <span className={active ? 'text-rose-800' : 'text-rose-400'}>
                      ({f.issue_count} {f.issue_count === 1 ? 'bug' : 'bugs'})
                    </span>
                  </button>
                )
              })}
            </div>
          )}
        </div>
      </section>

      {/* ================= MAIN GAME ARENA (RING + RINGSIDE BETTING) ================= */}
      <main className="max-w-[1560px] w-full mx-auto px-4 py-4 flex-1 grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* LEFT 8 COLUMNS: THE FIGHTING RING + CODE PROOF BELOW */}
        <div className="lg:col-span-8 flex flex-col gap-4">
          <FightingRing
            arena={arena}
            isRunning={isRunning}
            busy={busy}
            onStartFight={handleStartFight}
            onResetRing={handleReset}
          />

          {/* Daytona Result Summary Pills (when available) */}
          {arena.verification && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
              <ResultCard
                ok={arena.verification.pytest_passed}
                title="Syntax & API Integrity"
                detail={arena.verification.pytest_passed ? 'All classes & functions intact' : 'Broken syntax/API'}
              />
              <ResultCard
                ok={arena.verification.policy_passed}
                title="Daytona Security Check"
                detail={
                  arena.verification.policy_passed
                    ? '0 vulnerabilities left!'
                    : `${arena.verification.policy_violations.length} bug(s) survived`
                }
              />
              <ResultCard
                ok={arena.verification.constraint_passed}
                title="Crowd Handicap Rule"
                detail={arena.verification.constraint_note}
              />
            </div>
          )}

          {/* Code Diff & Daytona Sandbox Proof */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/90 overflow-hidden">
            <div className="px-4 py-2.5 border-b border-slate-800 bg-slate-950/70 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Code2 className="w-4 h-4 text-cyan-400" />
                <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                  Live Code & Daytona Sandbox Proof (`{arena.selected_file || 'service.py'}`)
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <TabBtn active={activeProofTab === 'code'} onClick={() => setActiveProofTab('code')}>
                  Target Code
                </TabBtn>
                <TabBtn
                  active={activeProofTab === 'diff'}
                  onClick={() => setActiveProofTab('diff')}
                  badge={arena.patch ? 'FIXED' : null}
                >
                  Blue Bot Patch Diff
                </TabBtn>
                <TabBtn active={activeProofTab === 'logs'} onClick={() => setActiveProofTab('logs')}>
                  Daytona Logs ({arena.logs.length})
                </TabBtn>
              </div>
            </div>

            <div className="p-3 bg-slate-950 max-h-[260px] overflow-auto font-mono text-xs leading-relaxed">
              {activeProofTab === 'diff' ? (
                arena.patch?.unified_diff ? (
                  <DiffViewer diff={arena.patch.unified_diff} />
                ) : (
                  <div className="text-slate-500 italic py-6 text-center">
                    Hit <strong>FIGHT!</strong> to watch Red Bot spot the bug and Blue Bot patch `{arena.selected_file}` live!
                  </div>
                )
              ) : activeProofTab === 'logs' ? (
                <div className="space-y-1.5">
                  {arena.logs.map((ev) => (
                    <div key={ev.id} className="flex items-start gap-2">
                      <span className="text-slate-500 shrink-0">{ev.timestamp}</span>
                      <span
                        className={`px-1.5 rounded border text-[10px] font-bold shrink-0 ${
                          SOURCE_STYLES[ev.source] || SOURCE_STYLES.ARENA
                        }`}
                      >
                        {ev.source}
                      </span>
                      <span className="text-slate-200">{ev.message}</span>
                    </div>
                  ))}
                  <div ref={logEndRef} />
                </div>
              ) : (
                <CodeViewer code={arena.current_code} />
              )}
            </div>
          </div>
        </div>

        {/* RIGHT 4 COLUMNS: RINGSIDE BETTING + HANDICAPS + LEADERBOARD + ALOOK */}
        <div className="lg:col-span-4 flex flex-col gap-4">
          {/* 1. BETTING BOOTH */}
          <div className="rounded-2xl border border-amber-500/35 bg-slate-900/95 p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-black uppercase tracking-wider text-amber-300 flex items-center gap-1.5">
                <Flame className="w-4 h-4" /> Ringside Betting Booth
              </h3>
              <span className="text-[11px] text-slate-400 flex items-center gap-1">
                {canConfigure ? 'Bets OPEN' : <><Lock className="w-3 h-3" /> Fight Live</>}
              </span>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <div className="col-span-2">
                <label className="text-[11px] text-slate-400 block mb-1">Your Nickname</label>
                <input
                  type="text"
                  value={spectatorName}
                  onChange={(e) => setSpectatorName(e.target.value)}
                  placeholder="judge_sg"
                  className="w-full px-2.5 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-xs text-slate-100 focus:outline-none focus:border-amber-400"
                />
              </div>
              <div>
                <label className="text-[11px] text-slate-400 block mb-1">Wager</label>
                <select
                  value={wager}
                  onChange={(e) => setWager(Number(e.target.value))}
                  className="w-full px-2 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-xs text-slate-100 focus:outline-none focus:border-amber-400"
                >
                  <option value={50}>50 pts</option>
                  <option value={150}>150 pts</option>
                  <option value={300}>300 pts</option>
                  <option value={500}>500 pts</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                disabled={!canConfigure}
                onClick={() => handlePlaceBet('RED')}
                className="py-2.5 px-3 rounded-xl font-black text-xs bg-rose-500/20 hover:bg-rose-500/35 text-rose-200 border-2 border-rose-500/60 transition cursor-pointer disabled:opacity-40"
              >
                🥊 BET RED ({poolStats.redTotal}p)
              </button>
              <button
                disabled={!canConfigure}
                onClick={() => handlePlaceBet('BLUE')}
                className="py-2.5 px-3 rounded-xl font-black text-xs bg-cyan-500/20 hover:bg-cyan-500/35 text-cyan-200 border-2 border-cyan-500/60 transition cursor-pointer disabled:opacity-40"
              >
                🛡️ BET BLUE ({poolStats.blueTotal}p)
              </button>
            </div>

            <div>
              <div className="flex justify-between text-[11px] text-slate-400 mb-1">
                <span>Red Odds {poolStats.redPct}%</span>
                <span>Blue Odds {poolStats.bluePct}%</span>
              </div>
              <div className="h-2.5 rounded-full overflow-hidden flex bg-slate-800">
                <div className="bg-rose-500 transition-all" style={{ width: `${poolStats.redPct}%` }} />
                <div className="bg-cyan-400 transition-all" style={{ width: `${poolStats.bluePct}%` }} />
              </div>
            </div>

            {arena.bets.length > 0 && (
              <div className="pt-2 border-t border-slate-800 space-y-1 max-h-24 overflow-y-auto">
                {arena.bets.map((b, idx) => (
                  <div key={idx} className="flex items-center justify-between text-xs">
                    <span className="text-slate-300">@{b.spectator}</span>
                    <div className="flex items-center gap-2">
                      <span className={`font-bold ${b.side === 'RED' ? 'text-rose-400' : 'text-cyan-400'}`}>
                        {b.side} {b.wager}p
                      </span>
                      {b.payout !== null && b.payout !== undefined && (
                        <span
                          className={`text-[11px] font-mono px-1.5 rounded ${
                            b.payout > 0 ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'
                          }`}
                        >
                          {b.payout > 0 ? `+${b.payout}` : b.payout}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* 2. HANDICAP / RULE INJECTOR */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-4 space-y-2.5">
            <h3 className="text-xs font-black uppercase tracking-wider text-violet-300 flex items-center gap-1.5">
              <Zap className="w-4 h-4" /> Throw a Handicap at Blue Bot
            </h3>
            <div className="flex flex-col gap-1.5">
              {arena.preset_constraints.map((preset, i) => {
                const isHighStakes = preset.includes('High-Stakes')
                const isActive = arena.active_constraint === preset
                return (
                  <button
                    key={i}
                    disabled={!canConfigure}
                    onClick={() => handleApplyConstraint(preset)}
                    className={`text-left px-2.5 py-1.5 rounded-lg text-xs border transition cursor-pointer disabled:opacity-40 ${
                      isActive
                        ? 'bg-violet-500/25 border-violet-400 text-white font-semibold'
                        : isHighStakes
                        ? 'bg-rose-950/35 border-rose-500/40 hover:border-rose-400 text-rose-200'
                        : 'bg-slate-950 border-slate-800 hover:border-slate-600 text-slate-300'
                    }`}
                  >
                    {preset}
                  </button>
                )
              })}
            </div>
            <div className="flex gap-1.5 pt-1">
              <input
                type="text"
                disabled={!canConfigure}
                value={customConstraint}
                onChange={(e) => setCustomConstraint(e.target.value)}
                placeholder="Custom handicap (e.g. max 30 lines)..."
                className="flex-1 px-2.5 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-xs text-slate-100 focus:outline-none focus:border-violet-400 disabled:opacity-40"
              />
              <button
                disabled={!canConfigure || !customConstraint.trim()}
                onClick={() => handleApplyConstraint(customConstraint)}
                className="px-3 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold transition cursor-pointer disabled:opacity-40"
              >
                Apply
              </button>
            </div>
          </div>

          {/* 3. LEADERBOARD */}
          <div className="rounded-2xl border border-slate-800 bg-slate-900/90 p-4 space-y-2">
            <h3 className="text-xs font-black uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
              <Trophy className="w-4 h-4" /> Spectator Leaderboard
            </h3>
            <div className="space-y-1.5 max-h-36 overflow-y-auto">
              {arena.leaderboard.map((row, idx) => (
                <div
                  key={row.name}
                  className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-950/70 border border-slate-800/80 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span className="w-5 text-slate-500 font-mono">#{idx + 1}</span>
                    <span className="font-semibold text-slate-200">@{row.name}</span>
                    {row.streak > 1 && (
                      <span className="text-[10px] px-1.5 rounded bg-amber-500/20 text-amber-300">🔥{row.streak}</span>
                    )}
                  </div>
                  <span className="font-mono font-bold text-emerald-300">{row.points} pts</span>
                </div>
              ))}
            </div>
          </div>

          {/* 4. ALOOK ROOM CROWD CHAT */}
          <div className="rounded-2xl border border-amber-500/30 bg-slate-900/90 p-4 space-y-2.5 flex-1 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-2">
                <h3 className="text-xs font-black uppercase tracking-wider text-amber-300 flex items-center gap-1.5">
                  <MessageSquare className="w-4 h-4" /> Alook Crowd Chat
                </h3>
                <a
                  href={arena.sponsors.alook_room_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-[11px] text-amber-300 hover:underline flex items-center gap-1"
                >
                  Join Room <ExternalLink className="w-3 h-3" />
                </a>
              </div>
              <div className="space-y-1 max-h-24 overflow-y-auto bg-slate-950/80 rounded-xl p-2.5 border border-slate-800 text-[11px] text-slate-300 font-mono">
                {arena.alook_feed.slice(-6).map((line, i) => (
                  <div key={i} className="leading-relaxed">
                    {line}
                  </div>
                ))}
              </div>
            </div>

            <form onSubmit={handleSendAlookMessage} className="flex gap-1.5 pt-1">
              <input
                type="text"
                value={alookChatInput}
                onChange={(e) => setAlookChatInput(e.target.value)}
                placeholder="Cheer or type /red, /blue, /rule ..."
                className="flex-1 px-2.5 py-1.5 rounded-lg bg-slate-950 border border-slate-700 text-xs text-slate-100 focus:outline-none focus:border-amber-400"
              />
              <button
                type="submit"
                className="px-2.5 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-200 transition cursor-pointer"
              >
                <Send className="w-3.5 h-3.5" />
              </button>
            </form>
          </div>
        </div>
      </main>
    </div>
  )
}

function TabBtn({ active, onClick, children, badge }) {
  return (
    <button
      onClick={onClick}
      className={`px-2.5 py-1 rounded-md text-xs font-semibold transition flex items-center gap-1.5 cursor-pointer ${
        active ? 'bg-slate-800 text-white border border-slate-600' : 'text-slate-400 hover:text-slate-200'
      }`}
    >
      {children}
      {badge && (
        <span className="text-[10px] px-1.5 rounded bg-emerald-500/25 text-emerald-300 font-bold">{badge}</span>
      )}
    </button>
  )
}

function ResultCard({ ok, title, detail }) {
  return (
    <div className="flex items-start gap-2 p-2.5 rounded-xl bg-slate-900/90 border border-slate-800">
      {ok ? (
        <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
      ) : (
        <XCircle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
      )}
      <div className="min-w-0">
        <div className="text-xs font-bold text-slate-200">{title}</div>
        <div className="text-[11px] text-slate-400 truncate" title={detail}>
          {detail}
        </div>
      </div>
    </div>
  )
}

function CodeViewer({ code }) {
  const lines = (code || '').split('\n')
  return (
    <div className="space-y-0.5">
      {lines.map((ln, idx) => (
        <div key={idx} className="flex">
          <span className="w-9 select-none text-right pr-3 text-slate-600">{idx + 1}</span>
          <span className="text-slate-200 whitespace-pre">{ln}</span>
        </div>
      ))}
    </div>
  )
}

function DiffViewer({ diff }) {
  const lines = diff.split('\n')
  return (
    <div className="space-y-0.5">
      {lines.map((ln, idx) => {
        let cls = 'text-slate-300'
        if (ln.startsWith('+++') || ln.startsWith('---')) cls = 'text-slate-400 font-bold'
        else if (ln.startsWith('@@')) cls = 'text-violet-300 bg-violet-500/10'
        else if (ln.startsWith('+')) cls = 'text-emerald-300 bg-emerald-500/10'
        else if (ln.startsWith('-')) cls = 'text-rose-300 bg-rose-500/10'
        return (
          <div key={idx} className={`px-2 py-0.5 rounded whitespace-pre ${cls}`}>
            {ln}
          </div>
        )
      })}
    </div>
  )
}
