import type { TraceRun, TraceStep, TripEvent } from './types'

/** Fold one streamed event into the behind-the-scenes runs (pure, so it is easy to test). */
export function applyTraceEvent(runs: TraceRun[], e: TripEvent): TraceRun[] {
  if (e.type === 'started') return [...runs, { phase: e.phase ?? 'run', steps: [], running: [] }]
  if (!runs.length || (e.type !== 'node_start' && e.type !== 'trace')) return runs
  const last = runs[runs.length - 1]
  const rest = runs.slice(0, -1)
  if (e.type === 'node_start') return [...rest, { ...last, running: [...new Set([...last.running, e.node])] }]
  const { type: _type, ...step } = e
  return [...rest, { ...last, steps: [...last.steps, step], running: last.running.filter((n) => n !== e.node) }]
}

/** Latest status of each node across runs; running beats finished. */
export function nodeStatus(runs: TraceRun[]): Record<string, TraceStep['status'] | 'running'> {
  const out: Record<string, TraceStep['status'] | 'running'> = {}
  for (const run of runs) for (const s of run.steps) out[s.node] = s.status
  for (const n of runs[runs.length - 1]?.running ?? []) out[n] = 'running'
  return out
}

/** Which outside services each node used (for the dashed links in the graph). */
export function servicesUsed(runs: TraceRun[]): Record<string, Set<string>> {
  const out: Record<string, Set<string>> = {}
  for (const run of runs)
    for (const s of run.steps) for (const c of s.calls) (out[c.kind] ??= new Set()).add(s.node)
  return out
}
