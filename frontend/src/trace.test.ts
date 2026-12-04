import { applyTraceEvent, nodeStatus, servicesUsed } from './trace'
import type { TraceRun, TraceStep } from './types'

const step = (node: string, extra: Partial<TraceStep> = {}): TraceStep => ({
  node, agent: node, status: 'ok', start_ms: 0, duration_ms: 10, reads: [], writes: {}, warnings: [], calls: [], ...extra,
})

test('started opens a run; node_start marks running; trace finishes it', () => {
  let runs: TraceRun[] = applyTraceEvent([], { type: 'started', thread_id: 't', phase: 'until approval' })
  runs = applyTraceEvent(runs, { type: 'node_start', node: 'flight', t_ms: 5 })
  expect(runs[0].running).toEqual(['flight'])
  runs = applyTraceEvent(runs, { type: 'trace', ...step('flight') })
  expect(runs[0]).toEqual({ phase: 'until approval', steps: [step('flight')], running: [] })
})

test('resume starts a second run and keeps the first', () => {
  let runs = applyTraceEvent([], { type: 'started', thread_id: 't' })
  runs = applyTraceEvent(runs, { type: 'trace', ...step('supervisor') })
  runs = applyTraceEvent(runs, { type: 'started', thread_id: 't', phase: 'after approval' })
  expect(runs.map((r) => r.phase)).toEqual(['run', 'after approval'])
  expect(runs[1].steps).toEqual([])
})

test('events before any run, and unrelated events, change nothing', () => {
  expect(applyTraceEvent([], { type: 'trace', ...step('flight') })).toEqual([])
  const runs = applyTraceEvent([], { type: 'started', thread_id: 't' })
  expect(applyTraceEvent(runs, { type: 'step', node: 'x', message: 'm', warnings: [] })).toBe(runs)
  // the same node starting twice is listed once
  const twice = applyTraceEvent(applyTraceEvent(runs, { type: 'node_start', node: 'a', t_ms: 0 }), { type: 'node_start', node: 'a', t_ms: 1 })
  expect(twice[0].running).toEqual(['a'])
})

test('nodeStatus: latest status wins, running beats finished; servicesUsed groups calls by kind', () => {
  const runs: TraceRun[] = [
    { phase: 'a', steps: [step('approval', { status: 'waiting' }), step('critic', { status: 'failed' })], running: [] },
    {
      phase: 'b',
      steps: [step('approval'), step('weather', { calls: [{ kind: 'a2a', name: 'weather-agent', start_ms: 0, ms: 3, ok: true }] })],
      running: ['critic'],
    },
  ]
  expect(nodeStatus(runs)).toEqual({ approval: 'ok', critic: 'running', weather: 'ok' })
  expect(servicesUsed(runs)).toEqual({ a2a: new Set(['weather']) })
  expect(nodeStatus([])).toEqual({})
})
