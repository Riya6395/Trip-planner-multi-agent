import { agentOf } from '../format'
import type { StepEvent } from '../types'

const COLOURS: Record<string, string> = {
  supervisor: 'bg-violet-400',
  flight: 'bg-sky-400',
  hotel: 'bg-amber-400',
  weather: 'bg-cyan-400',
  approval: 'bg-emerald-400',
  itinerary: 'bg-pink-400',
  budget: 'bg-lime-400',
  critic: 'bg-red-400',
}

export function Timeline({ steps, running }: { steps: StepEvent[]; running: boolean }) {
  if (!steps.length && !running) return null
  return (
    <details open={running} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
      <summary className="cursor-pointer text-sm font-semibold text-slate-400">
        Agents at work {running ? '' : `(${steps.length} steps)`}
      </summary>
      <ol className="mt-3 flex flex-col gap-2" aria-live="polite">
        {steps.map((s, i) => (
          <li key={i} className="flex items-start gap-2 text-sm">
            <span
              className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${COLOURS[agentOf(s.node)] ?? 'bg-slate-500'}`}
              aria-hidden
            />
            <div>
              <p>{s.message}</p>
              {s.warnings.map((w, j) => (
                <p key={j} className="text-xs text-amber-300">
                  {w}
                </p>
              ))}
            </div>
          </li>
        ))}
        {running && <li className="animate-pulse text-sm text-slate-500">Working…</li>}
      </ol>
    </details>
  )
}
