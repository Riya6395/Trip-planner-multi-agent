import { useState } from 'react'
import { nodeStatus, servicesUsed } from '../trace'
import type { GraphShape, TraceCall, TraceRun, TraceStep } from '../types'

// Fixed layout that follows the plan's flow left to right; unknown nodes fall back to the bottom row.
const POS: Record<string, [number, number]> = {
  supervisor: [70, 160], flight: [220, 80], hotel: [220, 160], weather: [220, 240], approval: [370, 160],
  itinerary: [520, 160], budget: [670, 160], critic: [810, 160],
  revise_flight: [520, 285], revise_hotel: [670, 285], revise_itinerary: [810, 285],
}
const SERVICES: Record<string, { label: string; at: [number, number] }> = {
  mcp: { label: 'MCP tool server', at: [300, 22] },
  llm: { label: 'LLM', at: [600, 22] },
  a2a: { label: 'Weather agent (A2A)', at: [70, 285] },
}
const scroll = 'min-h-0 flex-1 overflow-y-auto [scrollbar-width:thin]'
const W = 118
const H = 40

const STATUS_STYLE: Record<string, { stroke: string; fill: string; label: string }> = {
  idle: { stroke: 'var(--color-line)', fill: 'var(--color-raised)', label: 'not run' },
  running: { stroke: 'var(--color-marigold)', fill: 'color-mix(in srgb, var(--color-marigold) 14%, var(--color-raised))', label: 'running' },
  ok: { stroke: 'var(--color-ok)', fill: 'var(--color-raised)', label: 'ok' },
  warning: { stroke: 'var(--color-warn)', fill: 'var(--color-raised)', label: 'warning' },
  failed: { stroke: 'var(--color-bad)', fill: 'var(--color-raised)', label: 'failed' },
  waiting: { stroke: 'var(--color-marigold)', fill: 'var(--color-raised)', label: 'waiting for you' },
}
const ICON: Record<string, string> = { ok: '✓', warning: '⚠', failed: '✗', waiting: '⏸', running: '…', idle: '' }
const BAR: Record<string, string> = { ok: 'bg-ok', warning: 'bg-warn', failed: 'bg-bad', waiting: 'bg-marigold' }
const CALL_COLOR: Record<TraceCall['kind'], string> = { mcp: 'text-sky', a2a: 'text-sky', llm: 'text-[#b39dff]' }

function pos(node: string, i: number): [number, number] {
  return POS[node] ?? [80 + (i % 6) * 140, 310]
}

function AgentGraph({ graph, runs, selected, onSelect }: {
  graph: GraphShape
  runs: TraceRun[]
  selected: string | null
  onSelect: (node: string) => void
}) {
  const status = nodeStatus(runs)
  const used = servicesUsed(runs)
  return (
    <svg viewBox="0 0 880 320" className="w-full" role="group" aria-label="Agent graph">
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" fill="var(--color-ink-3)" />
        </marker>
      </defs>
      {/* Data from outside the graph: dashed links from each agent that called the service */}
      {Object.entries(SERVICES).map(([kind, svc]) =>
        used[kind] ? (
          <g key={kind} aria-label={`${svc.label} used by ${[...used[kind]].join(', ')}`}>
            {[...used[kind]].map((n) => {
              const [x, y] = pos(n, 0)
              return <line key={n} x1={x} y1={y} x2={svc.at[0]} y2={svc.at[1]} stroke="var(--color-sky)" strokeOpacity="0.35" strokeDasharray="3 4" />
            })}
            <rect x={svc.at[0] - 70} y={svc.at[1] - 13} width={140} height={26} rx={13} fill="var(--color-night)" stroke="var(--color-sky)" strokeOpacity="0.6" />
            <text x={svc.at[0]} y={svc.at[1] + 4} textAnchor="middle" fontSize="12" fill="var(--color-sky)">{svc.label}</text>
          </g>
        ) : null,
      )}
      {graph.edges.map((e, i) => {
        const [x1, y1] = pos(e.from, i)
        const [x2, y2] = pos(e.to, i)
        const dx = x2 - x1, dy = y2 - y1
        const len = Math.hypot(dx, dy) || 1
        const pad = Math.abs(dx) > Math.abs(dy) ? W / 2 + 4 : H / 2 + 4 // stop at the box edge
        const flowed = status[e.from] && status[e.to] && status[e.to] !== 'running'
        return (
          <line key={`${e.from}-${e.to}`} x1={x1 + (dx / len) * pad} y1={y1 + (dy / len) * pad}
            x2={x2 - (dx / len) * pad} y2={y2 - (dy / len) * pad}
            stroke={flowed ? 'var(--color-ink-2)' : 'var(--color-line)'} strokeWidth={flowed ? 1.6 : 1.2}
            strokeDasharray={e.conditional ? '5 4' : undefined} markerEnd="url(#arrow)" />
        )
      })}
      {graph.nodes.map((n, i) => {
        const [x, y] = pos(n, i)
        const s = status[n] ?? 'idle'
        const st = STATUS_STYLE[s]
        return (
          <g key={n} role="button" tabIndex={0} aria-label={`${n}: ${st.label}`} aria-pressed={selected === n}
            onClick={() => onSelect(n)} onKeyDown={(ev) => (ev.key === 'Enter' || ev.key === ' ') && onSelect(n)}
            className={`cursor-pointer ${s === 'running' ? 'motion-safe:animate-pulse' : ''}`}>
            <rect x={x - W / 2} y={y - H / 2} width={W} height={H} rx={10} fill={st.fill} stroke={st.stroke}
              strokeWidth={selected === n ? 3 : 1.6} />
            <text x={x} y={y + 4} textAnchor="middle" fontSize="13" fill="var(--color-ink)">
              {ICON[s] ? `${ICON[s]} ` : ''}{n.replace('_', ' ')}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

function Timeline({ runs, onSelect }: { runs: TraceRun[]; onSelect: (node: string) => void }) {
  return (
    <div className="flex flex-col gap-4">
      {runs.map((run, r) => {
        const total = Math.max(1, ...run.steps.map((s) => s.start_ms + s.duration_ms))
        return (
          <div key={r}>
            <p className="mb-1.5 text-[13px] text-ink-3">
              Run {r + 1} · {run.phase} · {(total / 1000).toFixed(2)} s
            </p>
            <ol className="flex flex-col gap-1" aria-label={`Timeline, run ${r + 1}`}>
              {run.steps.map((s, i) => (
                <li key={i}>
                  <button onClick={() => onSelect(s.node)} className="grid w-full grid-cols-[7.5rem_1fr_4.5rem] items-center gap-2 rounded-md px-1 py-0.5 text-left text-[13px] hover:bg-raised">
                    <span className="truncate text-ink-2">{s.node.replace('_', ' ')}</span>
                    <span className="relative h-3 rounded bg-raised">
                      <span className={`absolute inset-y-0 rounded ${BAR[s.status] ?? 'bg-ink-3'}`}
                        style={{ left: `${(s.start_ms / total) * 100}%`, width: `max(3px, ${(s.duration_ms / total) * 100}%)` }} />
                      {s.calls.filter((c) => c.kind === 'llm').map((c, j) => (
                        <span key={j} title="LLM call" className="absolute -bottom-1 h-1 rounded bg-[#b39dff]"
                          style={{ left: `${(c.start_ms / total) * 100}%`, width: `max(3px, ${(c.ms / total) * 100}%)` }} />
                      ))}
                    </span>
                    <span className="num text-right text-ink-3">{s.duration_ms} ms</span>
                  </button>
                </li>
              ))}
              {run.running.map((n) => (
                <li key={n} className="px-1 text-[13px] text-marigold motion-safe:animate-pulse">{n} running…</li>
              ))}
            </ol>
          </div>
        )
      })}
    </div>
  )
}

function Call({ c }: { c: TraceCall }) {
  const label = c.kind === 'llm' ? 'LLM' : c.kind === 'a2a' ? 'A2A' : 'MCP'
  return (
    <details className="rounded-lg border border-line bg-night/60 px-3 py-2">
      <summary className="num cursor-pointer text-[13px]">
        <span className={`font-semibold ${CALL_COLOR[c.kind]}`}>{label}</span> {c.name} · {c.ms} ms
        {c.tokens ? ` · ${c.tokens} tokens` : ''} · <span className={c.ok ? 'text-ok' : 'text-bad'}>{c.ok ? 'ok' : 'failed'}</span>
      </summary>
      <div className="mt-2 flex flex-col gap-2 text-[13px]">
        {c.args && <Block title="Sent" text={JSON.stringify(c.args, null, 2)} />}
        {c.result && <Block title="Returned" text={c.result} />}
        {c.prompt && <Block title="Prompt" text={c.prompt} />}
        {c.output && <Block title="Model answer" text={c.output} />}
      </div>
    </details>
  )
}

function Block({ title, text }: { title: string; text: string }) {
  return (
    <div>
      <p className="text-[12px] font-semibold uppercase tracking-wider text-ink-3">{title}</p>
      <pre className="mt-1 max-h-60 overflow-auto rounded-md bg-night p-2 text-[12px] leading-relaxed whitespace-pre-wrap text-ink-2">{text}</pre>
    </div>
  )
}

function Inspector({ steps }: { steps: TraceStep[] }) {
  if (!steps.length) return <p className="text-[14px] text-ink-3">This agent has not run yet.</p>
  return (
    <div className="flex flex-col gap-4">
      {steps.map((s, i) => (
        <div key={i} className="flex flex-col gap-2">
          <p className="num text-[14px]">
            <span className="font-semibold">{s.node.replace('_', ' ')}</span>{' '}
            <span className="text-ink-3">· {STATUS_STYLE[s.status]?.label} · started at {s.start_ms} ms · took {s.duration_ms} ms</span>
          </p>
          <div className="flex flex-wrap items-center gap-1.5 text-[13px]">
            <span className="text-ink-3">Read from state:</span>
            {s.reads.length ? s.reads.map((k) => <code key={k} className="rounded bg-raised px-1.5 py-0.5 text-ink-2">{k}</code>) : <span className="text-ink-3">nothing</span>}
          </div>
          <div className="text-[13px]">
            <span className="text-ink-3">Wrote to state:</span>
            {Object.keys(s.writes).length ? (
              <ul className="mt-1 flex flex-col gap-0.5">
                {Object.entries(s.writes).map(([k, v]) => (
                  <li key={k}><code className="rounded bg-raised px-1.5 py-0.5 text-marigold">{k}</code> <span className="text-ink-2">{v}</span></li>
                ))}
              </ul>
            ) : <span className="text-ink-3"> nothing</span>}
          </div>
          {s.warnings.map((w, j) => <p key={j} className="text-[13px] text-warn">{w}</p>)}
          {s.calls.length > 0 && (
            <div className="flex flex-col gap-1.5">
              <p className="text-[13px] text-ink-3">Calls ({s.calls.length}):</p>
              {s.calls.map((c, j) => <Call key={j} c={c} />)}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

/** Behind the scenes: the agent graph live, a timeline of the run, and what each agent read, wrote and called. */
export function TraceView({ graph, runs }: { graph: GraphShape | null; runs: TraceRun[] }) {
  const [picked, setPicked] = useState<string | null>(null)
  const all = runs.flatMap((r) => r.steps)
  const selected = picked ?? all[all.length - 1]?.node ?? null
  if (!graph || !runs.length)
    return <p className="m-auto text-center text-[14px] text-ink-3">Plan a trip to watch the agents work.</p>
  return (
    // Fits the panel: the graph keeps its size, timeline and inspector share the rest and scroll inside only if needed.
    <section className="@container flex min-h-0 flex-1 flex-col gap-3" aria-label="Behind the scenes">
      <div className="shrink-0 rounded-2xl border border-line bg-card px-4 pt-3 pb-2">
        <h2 className="text-[15px] font-semibold">How the agents work together</h2>
        <p className="text-[12px] text-ink-3">
          Dashed arrows are decisions; dashed links go to outside services. Select an agent to inspect it.
        </p>
        <div className="mx-auto max-w-3xl"><AgentGraph graph={graph} runs={runs} selected={selected} onSelect={setPicked} /></div>
      </div>
      <div className="grid min-h-0 flex-1 grid-rows-2 gap-3 @xl:grid-cols-2 @xl:grid-rows-1">
        <div className="flex min-h-0 flex-col rounded-2xl border border-line bg-card p-4">
          <h3 className="mb-2 text-[15px] font-semibold">Timeline</h3>
          <div className={scroll}><Timeline runs={runs} onSelect={setPicked} /></div>
          <p className="mt-2 text-[12px] text-ink-3">Violet line: time waiting for the LLM.</p>
        </div>
        <div className="flex min-h-0 flex-col rounded-2xl border border-line bg-card p-4">
          <h3 className="mb-2 text-[15px] font-semibold">Inspector</h3>
          <div className={scroll}><Inspector steps={all.filter((s) => s.node === selected)} /></div>
        </div>
      </div>
    </section>
  )
}
