import { agentOf } from '../format'
import type { StepEvent } from '../types'

const COLOURS: Record<string, string> = {
  supervisor: 'bg-violet-500',
  flight: 'bg-sky-500',
  hotel: 'bg-amber-500',
  weather: 'bg-cyan-500',
  approval: 'bg-emerald-500',
  itinerary: 'bg-pink-500',
  budget: 'bg-lime-600',
  critic: 'bg-red-500',
}

export function Timeline({ steps, running }: { steps: StepEvent[]; running: boolean }) {
  if (!steps.length && !running) return null
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-4">
      <h2 className="mb-3 text-sm font-semibold text-slate-500">Agents at work</h2>
      <ol className="flex flex-col gap-2" aria-live="polite">
        {steps.map((s, i) => (
          <li key={i} className="flex items-start gap-2 text-sm">
            <span
              className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${COLOURS[agentOf(s.node)] ?? 'bg-slate-400'}`}
              aria-hidden
            />
            <div>
              <p>{s.message}</p>
              {s.warnings.map((w, j) => (
                <p key={j} className="text-xs text-amber-700">
                  {w}
                </p>
              ))}
            </div>
          </li>
        ))}
        {running && <li className="animate-pulse text-sm text-slate-400">Working…</li>}
      </ol>
    </section>
  )
}
