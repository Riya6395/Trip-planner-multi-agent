import { inr } from '../format'
import { MapView } from './MapView'
import type { Budget, TripPlan } from '../types'

const PARTS: [keyof Budget, string, string][] = [
  ['flights_inr', 'Flights', 'bg-sky-500'],
  ['hotel_inr', 'Hotel', 'bg-amber-500'],
  ['activities_inr', 'Activities', 'bg-pink-500'],
  ['food_inr', 'Food', 'bg-lime-600'],
]

function BudgetBar({ b }: { b: Budget }) {
  const scale = Math.max(b.total_inr, b.budget_inr)
  return (
    <div>
      <p className="mb-1 text-sm">
        <span className="font-semibold">{inr(b.total_inr)}</span> of {inr(b.budget_inr)} ·{' '}
        <span className={b.within_budget ? 'text-emerald-700' : 'text-red-700'}>
          {b.within_budget ? `${inr(b.remaining_inr)} left` : `over by ${inr(-b.remaining_inr)}`}
        </span>
      </p>
      <div className="flex h-3 overflow-hidden rounded bg-slate-100" role="img" aria-label="Budget breakdown">
        {PARTS.map(([key, , colour]) => (
          <div key={key} className={colour} style={{ width: `${((b[key] as number) / scale) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-1 flex flex-wrap gap-3 text-xs text-slate-600">
        {PARTS.map(([key, label, colour]) => (
          <li key={key} className="flex items-center gap-1">
            <span className={`h-2 w-2 rounded-full ${colour}`} aria-hidden /> {label} {inr(b[key] as number)}
          </li>
        ))}
      </ul>
    </div>
  )
}

export function PlanView({ plan }: { plan: TripPlan }) {
  const r = plan.request
  if (!plan.days.length) {
    return (
      <section className="rounded-xl border border-red-200 bg-white p-4">
        <h2 className="font-semibold">Couldn't plan this trip</h2>
        {plan.warnings.map((w, i) => (
          <p key={i} className="text-sm text-red-700">
            {w}
          </p>
        ))}
      </section>
    )
  }
  return (
    <section className="flex flex-col gap-4">
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <h2 className="text-lg font-semibold">
          {r.destination}: {r.start_date} → {r.end_date}
        </h2>
        {plan.hotel && (
          <p className="text-sm text-slate-600">
            Staying at {plan.hotel.hotel.name} ({plan.hotel.hotel.area}), {plan.hotel.nights} nights
          </p>
        )}
        {plan.budget && <div className="mt-3"><BudgetBar b={plan.budget} /></div>}
        {plan.review && (
          <div className="mt-3 text-sm">
            <p className={plan.review.passed ? 'text-emerald-700' : 'text-amber-700'}>
              {plan.review.passed ? '✓ Checked by the critic' : '⚠ Critic found problems it could not fix'}
              {plan.review.rounds > 0 && ` after ${plan.review.rounds} revision round(s)`}
            </p>
            <ul className="text-xs text-slate-500">
              {[...plan.review.history, ...plan.review.issues].map((h, i) => (
                <li key={i}>{h}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <MapView days={plan.days} />
      {plan.usage && (
        <p className="text-xs text-slate-400">
          {(plan.usage.input_tokens + plan.usage.output_tokens).toLocaleString('en-IN')} tokens ·{' '}
          {plan.usage.latency_s}s · ${plan.usage.cost_usd.toFixed(4)}
        </p>
      )}
      <ol className="grid gap-3 sm:grid-cols-2">
        {plan.days.map((d, i) => (
          <li key={d.date} className="rounded-xl border border-slate-200 bg-white p-4">
            <h3 className="font-medium">
              Day {i + 1} · {d.date}{' '}
              <span className="text-sm text-slate-500">{d.weather === 'rain' ? '🌧 rain' : `☀ ${d.weather}`}</span>
            </h3>
            <ul className="mt-2 flex flex-col gap-1 text-sm">
              {d.activities.map((a) => (
                <li key={a.name}>
                  {a.name} <span className="text-xs text-slate-500">· {a.area} · {a.outdoor ? 'outdoor' : 'indoor'}</span>
                  {a.cost_inr > 0 && <span className="text-xs text-slate-500"> · {inr(a.cost_inr)}</span>}
                </li>
              ))}
            </ul>
            {d.note && <p className="mt-2 text-xs italic text-slate-500">{d.note}</p>}
          </li>
        ))}
      </ol>
      {plan.warnings.length > 0 && (
        <details className="rounded-xl border border-slate-200 bg-white p-4 text-sm">
          <summary className="cursor-pointer text-slate-600">Agent notes ({plan.warnings.length})</summary>
          <ul className="mt-2 text-xs text-slate-500">
            {plan.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
