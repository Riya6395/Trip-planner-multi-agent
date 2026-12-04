import { agentOf } from '../format'
import type { StepEvent } from '../types'

// Same meanings as everywhere else: sky = travel/weather, marigold = your choice, budget-legend colors for the rest.
const COLOURS: Record<string, string> = {
  supervisor: 'bg-ink-2',
  flight: 'bg-sky',
  hotel: 'bg-[#b39dff]',
  weather: 'bg-sky',
  approval: 'bg-marigold',
  itinerary: 'bg-[#ff9ec7]',
  budget: 'bg-[#9fe3d2]',
  critic: 'bg-warn',
}

export function Timeline({ steps, running }: { steps: StepEvent[]; running: boolean }) {
  if (!steps.length && !running) return null
  return (
    <details open={running} className="rounded-2xl border border-line bg-card p-4">
      <summary className="cursor-pointer text-[14px] font-semibold text-ink-2">
        Agents at work {running ? '' : `(${steps.length} steps)`}
      </summary>
      <ol className="mt-3 flex flex-col gap-2" aria-live="polite">
        {steps.map((s, i) => (
          <li key={i} className="flex items-start gap-2 text-[14px]">
            <span
              className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${COLOURS[agentOf(s.node)] ?? 'bg-ink-3'}`}
              aria-hidden
            />
            <div>
              <p>{s.message}</p>
              {s.warnings.map((w, j) => (
                <p key={j} className="text-[13px] text-warn">
                  {w}
                </p>
              ))}
            </div>
          </li>
        ))}
        {running && <li className="motion-safe:animate-pulse text-[14px] text-ink-3">Working…</li>}
      </ol>
    </details>
  )
}
