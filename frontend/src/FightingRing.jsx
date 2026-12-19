import { CheckCircle2, Play, RotateCcw, Shield, XCircle, Zap } from 'lucide-react'

const FIGHT_STEPS = [
  { key: 'BETTING', label: 'Ready: Place Bets' },
  { key: 'RED_AUDIT', label: 'Punch 1: Red Finds Bug' },
  { key: 'BLUE_PATCH', label: 'Punch 2: Blue Fixes Code' },
  { key: 'VERIFY', label: 'Punch 3: Daytona Tests Fix' },
  { key: 'SETTLED', label: 'K.O. Verdict!' },
]

export default function FightingRing({
  arena,
  isRunning,
  busy,
  onStartFight,
  onResetRing,
}) {
  const {
    phase,
    red_hp: redHp,
    blue_hp: blueHp,
    red_score: redScore,
    blue_score: blueScore,
    round_counter: roundNum,
    winner,
    win_reason: winReason,
    fighter_callout: callout,
    repo_label: repoLabel,
    selected_file: selectedFile,
    active_constraint: constraint,
    red_move: redMove,
    blue_move: blueMove,
    verification,
  } = arena

  const redAttacking = phase === 'RED_AUDIT'
  const blueAttacking = phase === 'BLUE_PATCH'
  const verifying = phase === 'VERIFY'
  const settled = phase === 'SETTLED'

  const redKO = settled && winner === 'BLUE'
  const blueKO = settled && winner === 'RED'
  const redWins = settled && winner === 'RED'
  const blueWins = settled && winner === 'BLUE'

  const shakeRing = redAttacking || blueAttacking

  return (
    <div className="rounded-2xl border-2 border-slate-700/90 bg-slate-950 overflow-hidden shadow-2xl shadow-black/60 select-none">
      {/* ================= 1. ARCADE HEALTH BARS HUD ================= */}
      <div className="bg-gradient-to-b from-slate-900 via-slate-950 to-slate-950/90 px-4 pt-3.5 pb-2.5 border-b border-slate-800/90 space-y-2.5">
        <div className="grid grid-cols-11 items-center gap-2">
          {/* RED FIGHTER HEALTH BAR */}
          <div className="col-span-5 space-y-1">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-rose-500 to-orange-600 border-2 border-amber-300 flex items-center justify-center font-black text-xs text-white shadow">
                  RED
                </div>
                <div>
                  <div className="text-xs sm:text-sm font-black uppercase tracking-wider text-rose-400 leading-none">
                    Red Bug-Hunter
                  </div>
                  <div className="text-[10px] text-slate-400 font-semibold">
                    Finds Bugs • Wins: {redScore}
                  </div>
                </div>
              </div>
              <span className="font-mono font-black text-sm text-amber-300">{redHp} HP</span>
            </div>

            <div className="h-5 w-full bg-slate-900 border-2 border-amber-400/90 rounded-sm p-0.5 -skew-x-12 relative overflow-hidden shadow-inner">
              <div
                className="absolute inset-y-0.5 left-0.5 bg-amber-300 transition-all duration-700 delay-200"
                style={{ width: `calc(${redHp}% - 4px)` }}
              />
              <div
                className="relative h-full bg-gradient-to-r from-rose-600 via-red-500 to-orange-400 transition-all duration-300"
                style={{ width: `${redHp}%` }}
              />
            </div>
          </div>

          {/* CENTER KO / ROUND BADGE */}
          <div className="col-span-1 flex flex-col items-center justify-center">
            <div className="w-12 h-12 rounded-xl bg-gradient-to-b from-amber-300 via-amber-500 to-orange-600 p-0.5 shadow-lg shadow-amber-500/25">
              <div className="w-full h-full rounded-[10px] bg-slate-950 flex flex-col items-center justify-center leading-none">
                <span className="text-[9px] font-bold text-amber-300 uppercase">RND {roundNum}</span>
                <span className="text-sm font-black tracking-tighter text-white mt-0.5">
                  {settled ? 'K.O.' : 'VS'}
                </span>
              </div>
            </div>
          </div>

          {/* BLUE FIGHTER HEALTH BAR */}
          <div className="col-span-5 space-y-1">
            <div className="flex items-center justify-between">
              <span className="font-mono font-black text-sm text-amber-300">{blueHp} HP</span>
              <div className="flex items-center gap-2 text-right">
                <div>
                  <div className="text-xs sm:text-sm font-black uppercase tracking-wider text-cyan-300 leading-none">
                    Blue Patch-Bot
                  </div>
                  <div className="text-[10px] text-slate-400 font-semibold">
                    Fixes Code • Wins: {blueScore}
                  </div>
                </div>
                <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-400 to-blue-600 border-2 border-amber-300 flex items-center justify-center font-black text-xs text-slate-950 shadow">
                  BLU
                </div>
              </div>
            </div>

            <div className="h-5 w-full bg-slate-900 border-2 border-amber-400/90 rounded-sm p-0.5 skew-x-12 relative overflow-hidden shadow-inner flex justify-end">
              <div
                className="absolute inset-y-0.5 right-0.5 bg-amber-300 transition-all duration-700 delay-200"
                style={{ width: `calc(${blueHp}% - 4px)` }}
              />
              <div
                className="relative h-full bg-gradient-to-l from-cyan-500 via-sky-400 to-emerald-400 transition-all duration-300"
                style={{ width: `${blueHp}%` }}
              />
            </div>
          </div>
        </div>

        {/* Step-by-Step Fight Tracker Bar */}
        <div className="grid grid-cols-5 gap-1.5">
          {FIGHT_STEPS.map((st, idx) => {
            const activeIdx = FIGHT_STEPS.findIndex((x) => x.key === phase)
            const current = st.key === phase
            const done = idx < activeIdx || phase === 'SETTLED'
            return (
              <div
                key={st.key}
                className={`px-2 py-1 rounded-md text-center text-[10px] sm:text-[11px] font-bold border truncate transition ${
                  current
                    ? 'bg-amber-400 text-slate-950 border-amber-200 shadow-sm'
                    : done
                    ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35'
                    : 'bg-slate-900/80 text-slate-500 border-slate-800'
                }`}
              >
                {st.label}
              </div>
            )
          })}
        </div>
      </div>

      {/* ================= 2. VISUAL BOXING / BATTLE RING CANVAS ================= */}
      <div
        className={`relative h-[370px] sm:h-[390px] w-full overflow-hidden bg-gradient-to-b from-[#0b0f29] via-[#111638] to-[#090d1f] ${
          shakeRing ? 'animate-ring-shake' : ''
        }`}
      >
        {/* Stadium Spotlights */}
        <div
          className="pointer-events-none absolute -top-10 left-8 w-56 h-80 opacity-25 rotate-12"
          style={{
            background: 'linear-gradient(180deg, rgba(244,63,94,0.65) 0%, transparent 100%)',
            clipPath: 'polygon(35% 0%, 65% 0%, 100% 100%, 0% 100%)',
          }}
        />
        <div
          className="pointer-events-none absolute -top-10 right-8 w-56 h-80 opacity-25 -rotate-12"
          style={{
            background: 'linear-gradient(180deg, rgba(6,182,212,0.65) 0%, transparent 100%)',
            clipPath: 'polygon(35% 0%, 65% 0%, 100% 100%, 0% 100%)',
          }}
        />

        {/* LIVE IN-RING SPEECH / CODE ATTACK CARDS (OVERHEAD JUMBOTRON) */}
        <div className="absolute top-2.5 inset-x-3 z-30 pointer-events-none">
          {phase === 'BETTING' && (
            <div className="mx-auto max-w-lg px-4 py-2 rounded-xl bg-slate-950/85 border border-slate-700/80 backdrop-blur text-center shadow-lg">
              <div className="text-[11px] font-bold uppercase tracking-wider text-amber-300">
                File in the Ring: <span className="font-mono text-white">{repoLabel ? `${repoLabel} / ${selectedFile}` : selectedFile}</span>
              </div>
              <div className="text-xs text-slate-300 mt-0.5">
                Place a bet on the right, optionally pick a handicap rule, then hit <strong>FIGHT!</strong>
              </div>
            </div>
          )}

          {phase !== 'BETTING' && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {/* RED'S ATTACK SPEECH BUBBLE */}
              <div
                className={`rounded-xl p-2.5 border backdrop-blur transition-all ${
                  redAttacking
                    ? 'bg-rose-950/95 border-rose-400 shadow-lg shadow-rose-500/30 scale-[1.01]'
                    : 'bg-slate-950/90 border-rose-500/40'
                }`}
              >
                {redMove ? (
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[11px] font-black uppercase text-rose-300">
                        💥 Red&apos;s Attack: {redMove.title}
                      </span>
                      <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-rose-500/25 text-rose-200 shrink-0">
                        -{redMove.damage_hp} HP
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-200 leading-snug">{redMove.plain_english}</p>
                    <div className="px-2 py-1 rounded bg-black/60 border border-rose-500/30 font-mono text-[10px] text-rose-300 truncate">
                      {redMove.code_snippet}
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-rose-200 font-semibold py-2 animate-pulse">
                    🔍 Red Bug-Hunter is scanning `{selectedFile}` in Daytona...
                  </div>
                )}
              </div>

              {/* BLUE'S COUNTER SPEECH BUBBLE */}
              <div
                className={`rounded-xl p-2.5 border backdrop-blur transition-all ${
                  blueAttacking
                    ? 'bg-cyan-950/95 border-cyan-300 shadow-lg shadow-cyan-500/30 scale-[1.01]'
                    : blueMove
                    ? 'bg-slate-950/90 border-cyan-500/40'
                    : 'bg-slate-950/60 border-slate-800/80'
                }`}
              >
                {blueMove ? (
                  <div className="space-y-1">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[11px] font-black uppercase text-cyan-300">
                        🛡️ Blue&apos;s Fix: {blueMove.title}
                      </span>
                      <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-cyan-500/25 text-cyan-200 shrink-0">
                        -{blueMove.damage_hp} HP
                      </span>
                    </div>
                    <p className="text-[11px] text-slate-200 leading-snug line-clamp-1">
                      {blueMove.plain_english}
                    </p>
                    <div className="px-2 py-1 rounded bg-black/60 border border-emerald-500/30 font-mono text-[10px] text-emerald-300 truncate">
                      {blueMove.code_snippet}
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-400 italic py-2">
                    Waiting for Red&apos;s punch before Blue writes a counter-patch...
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        {/* Cheering Spectator Crowd Silhouettes */}
        <div className="absolute bottom-[132px] inset-x-0 flex items-end justify-around px-4 opacity-35 pointer-events-none">
          {Array.from({ length: 22 }).map((_, i) => (
            <div
              key={i}
              className="animate-crowd flex flex-col items-center"
              style={{ animationDelay: `${(i % 5) * 0.15}s` }}
            >
              <div className="w-3.5 h-3.5 rounded-full bg-slate-400" />
              <div className="w-6 h-5 rounded-t-lg bg-slate-500 mt-0.5" />
            </div>
          ))}
        </div>

        {/* K.O. / VICTORY BANNER */}
        {settled && winner && (
          <div className="absolute top-[132px] inset-x-0 flex flex-col items-center z-30 pointer-events-none px-4 text-center">
            <div
              className={`px-5 py-1 rounded-2xl border-2 font-black text-xl sm:text-2xl italic tracking-wider uppercase shadow-2xl ${
                winner === 'BLUE'
                  ? 'bg-cyan-950/95 border-cyan-300 text-cyan-200 shadow-cyan-500/40'
                  : 'bg-rose-950/95 border-rose-300 text-rose-200 shadow-rose-500/40'
              }`}
            >
              K.O.! {winner} BOT WINS!
            </div>
          </div>
        )}

        {/* DAYTONA REFEREE SCAN BEAM DURING VERIFY PHASE */}
        {verifying && (
          <div className="absolute top-[128px] inset-x-0 flex flex-col items-center z-30 pointer-events-none">
            <div className="px-4 py-1 rounded-xl bg-emerald-950/95 border border-emerald-400 text-emerald-200 text-xs font-extrabold uppercase tracking-wider flex items-center gap-2 shadow-lg">
              <Shield className="w-4 h-4 text-emerald-400 animate-spin" />
              Daytona Sandbox Testing Blue&apos;s Fix...
            </div>
            <div className="w-1.5 h-44 bg-gradient-to-b from-emerald-400/80 via-emerald-300/40 to-transparent animate-scan-beam mt-1" />
          </div>
        )}

        {/* ================= BOXING RING POSTS, ROPES & PERSPECTIVE MAT ================= */}
        <div className="absolute bottom-[118px] left-[10%] w-3.5 h-28 bg-gradient-to-b from-rose-500 to-slate-800 rounded-t-md border border-rose-300/50 z-10" />
        <div className="absolute bottom-[118px] right-[10%] w-3.5 h-28 bg-gradient-to-b from-cyan-400 to-slate-800 rounded-t-md border border-cyan-300/50 z-10" />

        <div className="absolute bottom-[202px] left-[10.5%] right-[10.5%] h-[3px] bg-gradient-to-r from-rose-500 via-violet-400 to-cyan-400 shadow-[0_0_10px_rgba(167,139,250,0.8)] z-10" />
        <div className="absolute bottom-[174px] left-[10.5%] right-[10.5%] h-[3px] bg-gradient-to-r from-rose-500 via-slate-200 to-cyan-400 shadow-[0_0_8px_rgba(255,255,255,0.6)] z-10" />
        <div className="absolute bottom-[144px] left-[10.5%] right-[10.5%] h-[3px] bg-gradient-to-r from-rose-500 via-violet-400 to-cyan-400 shadow-[0_0_10px_rgba(167,139,250,0.8)] z-10" />

        <div
          className="absolute bottom-5 left-[4%] right-[4%] h-[126px] bg-gradient-to-b from-slate-800 via-slate-900 to-slate-950 border-t-4 border-b-8 border-x-4 border-indigo-400/60 shadow-2xl z-10 flex items-center justify-center"
          style={{
            clipPath: 'polygon(7% 0%, 93% 0%, 100% 100%, 0% 100%)',
          }}
        >
          <div className="px-6 py-2 rounded-full border-2 border-slate-700/80 bg-slate-950/50 text-slate-500 font-black tracking-[0.25em] text-xs sm:text-sm uppercase">
            DAYTONA RING
          </div>
        </div>

        <div className="absolute bottom-0 left-[4%] right-[4%] h-6 bg-gradient-to-r from-rose-950 via-indigo-950 to-cyan-950 border-t border-amber-400/50 z-20 flex items-center justify-center">
          <span className="text-[10px] font-bold tracking-widest uppercase text-amber-300/90 truncate px-3">
            Active Rule: {constraint}
          </span>
        </div>

        {/* ================= THE TWO FIGHTERS IN THE RING ================= */}
        <div className="absolute inset-x-0 bottom-[38px] flex items-end justify-between px-[15%] sm:px-[20%] z-20 pointer-events-none">
          {/* LEFT FIGHTER: RED */}
          <div
            className={`relative transition-all duration-500 ease-out ${
              redAttacking
                ? 'translate-x-24 sm:translate-x-44 scale-105 z-30'
                : blueAttacking
                ? '-translate-x-5 -rotate-6 animate-hit-flash'
                : verifying
                ? 'translate-x-12 sm:translate-x-20'
                : redKO
                ? '-translate-x-6 translate-y-10 -rotate-90 opacity-75'
                : redWins
                ? 'animate-fighter-victory'
                : 'animate-fighter-idle'
            }`}
          >
            {redKO && <div className="absolute -top-8 left-4 text-lg font-bold">💫</div>}
            <FighterCharacter color="red" punching={redAttacking || verifying} victory={redWins} />
            <div className="w-24 h-4 bg-black/55 rounded-full blur-[2px] mx-auto -mt-2" />
          </div>

          {/* IMPACT BADGE */}
          {(redAttacking || blueAttacking) && (
            <div className="absolute left-1/2 -translate-x-1/2 bottom-16 z-30 flex flex-col items-center">
              <div className="w-16 h-16 rounded-full bg-amber-300/30 border-2 border-amber-300 animate-ping absolute" />
              <div className="px-3 py-1 rounded-full bg-amber-400 text-slate-950 font-black text-xs uppercase shadow-xl flex items-center gap-1">
                <Zap className="w-3.5 h-3.5 fill-current" />
                {redAttacking ? 'BUG HIT!' : 'PATCH COUNTER!'}
              </div>
            </div>
          )}

          {/* RIGHT FIGHTER: BLUE */}
          <div
            className={`relative transition-all duration-500 ease-out ${
              blueAttacking
                ? '-translate-x-24 sm:-translate-x-44 scale-105 z-30'
                : redAttacking
                ? 'translate-x-5 rotate-6 animate-hit-flash'
                : verifying
                ? '-translate-x-12 sm:-translate-x-20'
                : blueKO
                ? 'translate-x-6 translate-y-10 rotate-90 opacity-75'
                : blueWins
                ? 'animate-fighter-victory'
                : 'animate-fighter-idle-delayed'
            }`}
          >
            {blueAttacking && (
              <div className="absolute -inset-3 rounded-full border-2 border-cyan-300/80 bg-cyan-400/10 animate-pulse pointer-events-none" />
            )}
            {blueKO && <div className="absolute -top-8 right-4 text-lg font-bold">💫</div>}
            <FighterCharacter color="blue" mirrored punching={blueAttacking || verifying} victory={blueWins} />
            <div className="w-24 h-4 bg-black/55 rounded-full blur-[2px] mx-auto -mt-2" />
          </div>
        </div>

        {/* Front Corner Posts */}
        <div className="pointer-events-none absolute bottom-4 left-[3.5%] w-4 h-28 bg-gradient-to-b from-rose-400 to-rose-950 rounded-t-md border border-rose-300/70 z-30 shadow-lg" />
        <div className="pointer-events-none absolute bottom-4 right-[3.5%] w-4 h-28 bg-gradient-to-b from-cyan-300 to-cyan-950 rounded-t-md border border-cyan-200/70 z-30 shadow-lg" />
      </div>

      {/* ================= 3. REFEREE VERDICT EXPLAINER (WHEN SETTLED) ================= */}
      {settled && verification && (
        <div
          className={`px-4 py-2.5 border-t flex flex-wrap items-center justify-between gap-2 text-xs ${
            winner === 'BLUE'
              ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-100'
              : 'bg-rose-950/40 border-rose-500/40 text-rose-100'
          }`}
        >
          <div className="font-semibold">
            <strong>Why {winner} Won:</strong> {winReason}
          </div>
          <div className="flex items-center gap-3 text-[11px] font-mono">
            <span className="flex items-center gap-1">
              {verification.pytest_passed ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              ) : (
                <XCircle className="w-3.5 h-3.5 text-rose-400" />
              )}
              Code Compiles
            </span>
            <span className="flex items-center gap-1">
              {verification.policy_passed ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              ) : (
                <XCircle className="w-3.5 h-3.5 text-rose-400" />
              )}
              Bug Fixed
            </span>
            <span className="flex items-center gap-1">
              {verification.constraint_passed ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              ) : (
                <XCircle className="w-3.5 h-3.5 text-rose-400" />
              )}
              Handicap Met
            </span>
          </div>
        </div>
      )}

      {/* ================= 4. RINGSIDE ANNOUNCER & FIGHT BUTTON BAR ================= */}
      <div className="bg-slate-900 border-t border-slate-800 px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0 flex-1">
          <span className="px-2 py-0.5 rounded bg-amber-400/20 border border-amber-400/40 text-amber-300 text-[11px] font-black uppercase shrink-0">
            Ringside Mic
          </span>
          <p className="text-xs sm:text-sm font-bold text-slate-100 truncate" title={callout}>
            {callout}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            onClick={onResetRing}
            disabled={isRunning}
            className="px-3 py-2 rounded-xl text-xs font-bold border border-slate-700 bg-slate-800 hover:bg-slate-700 text-slate-200 flex items-center gap-1.5 transition cursor-pointer disabled:opacity-40"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>
          <button
            onClick={onStartFight}
            disabled={isRunning || busy}
            className="px-5 py-2 rounded-xl text-xs sm:text-sm font-black uppercase tracking-wider bg-gradient-to-r from-rose-500 via-amber-500 to-cyan-500 hover:brightness-110 text-slate-950 shadow-lg shadow-amber-500/20 flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
          >
            <Play className="w-4 h-4 fill-current" />
            {isRunning ? 'Fighting...' : settled ? 'Fight Next Round!' : 'FIGHT!'}
          </button>
        </div>
      </div>
    </div>
  )
}

function FighterCharacter({ color, mirrored = false, punching = false, victory = false }) {
  const isRed = color === 'red'
  const primary = isRed ? '#f43f5e' : '#06b6d4'
  const dark = isRed ? '#9f1239' : '#0e7490'
  const glow = isRed ? '#fb7185' : '#67e8f9'
  const headband = isRed ? '#facc15' : '#34d399'

  return (
    <svg width="118" height="140" viewBox="0 0 128 152" className={mirrored ? '-scale-x-100' : ''}>
      <path d="M36 26 Q18 22 12 32 Q24 35 36 31 Z" fill={headband} />
      <rect x="40" y="14" width="38" height="34" rx="12" fill="#1e293b" stroke={primary} strokeWidth="3" />
      <rect x="39" y="22" width="40" height="7" rx="2" fill={headband} />
      <rect x="52" y="31" width="22" height="8" rx="4" fill={glow} />

      <path d="M36 52 L82 52 L76 100 L42 100 Z" fill={primary} stroke="#0f172a" strokeWidth="3" />
      <circle cx="59" cy="72" r="8" fill={dark} stroke={glow} strokeWidth="2" />
      <rect x="41" y="93" width="36" height="8" rx="2" fill="#facc15" stroke="#0f172a" strokeWidth="2" />

      {victory ? (
        <g>
          <path d="M40 58 L24 22" stroke="#cbd5e1" strokeWidth="10" strokeLinecap="round" />
          <circle cx="22" cy="18" r="12" fill={primary} stroke="#fff" strokeWidth="2.5" />
        </g>
      ) : (
        <g>
          <path
            d="M42 60 L30 76 L48 68"
            stroke="#cbd5e1"
            strokeWidth="9"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
          <circle cx="52" cy="66" r="11" fill={dark} stroke={glow} strokeWidth="2" />
        </g>
      )}

      {victory ? (
        <g>
          <path d="M78 58 L96 20" stroke="#e2e8f0" strokeWidth="10" strokeLinecap="round" />
          <circle cx="98" cy="16" r="13" fill={primary} stroke="#fff" strokeWidth="2.5" />
        </g>
      ) : punching ? (
        <g>
          <line x1="78" y1="62" x2="114" y2="58" stroke="#f8fafc" strokeWidth="11" strokeLinecap="round" />
          <circle cx="115" cy="58" r="13" fill={primary} stroke="#fef08a" strokeWidth="3" />
          <line x1="88" y1="45" x2="118" y2="45" stroke="#fef08a" strokeWidth="2.5" strokeLinecap="round" />
          <line x1="92" y1="73" x2="120" y2="73" stroke="#fef08a" strokeWidth="2.5" strokeLinecap="round" />
        </g>
      ) : (
        <g>
          <path
            d="M76 58 L92 72 L84 56"
            stroke="#e2e8f0"
            strokeWidth="10"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
          <circle cx="86" cy="54" r="12" fill={primary} stroke="#fff" strokeWidth="2.5" />
        </g>
      )}

      <path d="M48 101 L34 136" stroke="#334155" strokeWidth="12" strokeLinecap="round" />
      <path d="M70 101 L86 136" stroke="#334155" strokeWidth="12" strokeLinecap="round" />
      <rect x="22" y="132" width="22" height="11" rx="5" fill={dark} stroke={glow} strokeWidth="2" />
      <rect x="76" y="132" width="22" height="11" rx="5" fill={primary} stroke="#fff" strokeWidth="2" />
    </svg>
  )
}
