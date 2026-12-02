import { useState, type FormEvent } from 'react'
import { downloadPlanPdf } from '../api'
import { directionsUrl, inr } from '../format'
import type { Budget, DayPlan, EditOp, TripPlan } from '../types'
import { Flights } from './Flights'
import { MapView } from './MapView'

const PARTS: [keyof Budget, string, string][] = [
  ['flights_inr', 'Travel', 'bg-sky-400'],
  ['hotel_inr', 'Hotel', 'bg-amber-400'],
  ['activities_inr', 'Activities', 'bg-pink-400'],
  ['food_inr', 'Food', 'bg-lime-400'],
]

const card = 'rounded-xl border border-slate-800 bg-slate-900 p-4'

function BudgetBar({ b }: { b: Budget }) {
  const scale = Math.max(b.total_inr, b.budget_inr)
  return (
    <div>
      <p className="mb-1 text-sm">
        <span className="font-semibold">{inr(b.total_inr)}</span> of {inr(b.budget_inr)} ·{' '}
        <span className={b.within_budget ? 'text-emerald-400' : 'text-red-400'}>
          {b.within_budget ? `${inr(b.remaining_inr)} left` : `over by ${inr(-b.remaining_inr)}`}
        </span>
      </p>
      <div className="flex h-3 overflow-hidden rounded bg-slate-800" role="img" aria-label="Budget breakdown">
        {PARTS.map(([key, , colour]) => (
          <div key={key} className={colour} style={{ width: `${((b[key] as number) / scale) * 100}%` }} />
        ))}
      </div>
      <ul className="mt-1 flex flex-wrap gap-3 text-xs text-slate-400">
        {PARTS.map(([key, label, colour]) => (
          <li key={key} className="flex items-center gap-1">
            <span className={`h-2 w-2 rounded-full ${colour}`} aria-hidden /> {label} {inr(b[key] as number)}
          </li>
        ))}
      </ul>
    </div>
  )
}

function DownloadButton({ plan }: { plan: TripPlan }) {
  const [state, setState] = useState<'idle' | 'busy' | string>('idle')
  async function download() {
    setState('busy')
    try {
      await downloadPlanPdf(plan)
      setState('idle')
    } catch (e) {
      setState((e as Error).message)
    }
  }
  return (
    <div className="shrink-0 text-right">
      <button
        onClick={download}
        disabled={state === 'busy'}
        className="rounded-md border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-40"
      >
        {state === 'busy' ? 'Preparing…' : '⬇ Download PDF'}
      </button>
      {state !== 'idle' && state !== 'busy' && <p className="mt-1 text-xs text-red-400">{state}</p>}
    </div>
  )
}

function DayCard({
  day,
  n,
  onEdit,
  directions,
  busy,
}: {
  day: DayPlan
  n: number
  onEdit?: (ops: EditOp[]) => void
  directions?: string
  busy?: boolean
}) {
  const [name, setName] = useState('')
  function add(e: FormEvent) {
    e.preventDefault()
    if (!name.trim()) return
    onEdit?.([{ op: 'add', day: n, name: name.trim() }])
    setName('')
  }
  return (
    <li className={card}>
      <h3 className="font-medium">
        Day {n} · {day.date}{' '}
        <span className="text-sm text-slate-400">{day.weather === 'rain' ? '🌧 rain' : `☀ ${day.weather}`}</span>
      </h3>
      <ul className="mt-2 flex flex-col gap-1 text-sm">
        {day.activities.map((a) => (
          <li key={a.name} className="group flex items-start justify-between gap-2">
            <span>
              {a.name}{' '}
              <span className="text-xs text-slate-500">
                · {a.source?.startsWith('user:') ? 'added by you' : `${a.area} · ${a.outdoor ? 'outdoor' : 'indoor'}`}
                {a.cost_inr > 0 && ` · ${inr(a.cost_inr)}`}
              </span>
            </span>
            {onEdit && (
              <button
                onClick={() => onEdit([{ op: 'remove', day: n, name: a.name }])}
                disabled={busy}
                aria-label={`Remove ${a.name} from day ${n}`}
                className="text-slate-500 hover:text-red-400 disabled:opacity-40"
              >
                ×
              </button>
            )}
          </li>
        ))}
        {!day.activities.length && <li className="text-slate-500">Nothing planned yet</li>}
      </ul>
      {day.note && <p className="mt-2 text-xs italic text-slate-500">{day.note}</p>}
      {directions && day.activities.length > 0 && (
        <a
          href={directions}
          target="_blank"
          rel="noreferrer"
          aria-label={`Open turn-by-turn directions for day ${n} in Google Maps`}
          className="mt-3 inline-block rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-500"
        >
          Open turn-by-turn in Google Maps ↗
        </a>
      )}
      {onEdit && (
        <form onSubmit={add} className="mt-3 flex gap-2">
          <label htmlFor={`add-${n}`} className="sr-only">
            Add to day {n}
          </label>
          <input
            id={`add-${n}`}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Add your own…"
            disabled={busy}
            className="min-w-0 flex-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 text-xs placeholder:text-slate-600"
          />
          <button
            type="submit"
            disabled={busy || !name.trim()}
            className="rounded-md bg-slate-700 px-2 py-1 text-xs hover:bg-slate-600 disabled:opacity-40"
          >
            Add
          </button>
        </form>
      )}
    </li>
  )
}

export function PlanView({ plan, onEdit, busy }: { plan: TripPlan; onEdit?: (ops: EditOp[]) => void; busy?: boolean }) {
  const r = plan.request
  if (!plan.days.length) {
    return (
      <section className="rounded-xl border border-red-500/40 bg-slate-900 p-4">
        <h2 className="font-semibold">Couldn't plan this trip</h2>
        {plan.warnings.map((w, i) => (
          <p key={i} className="text-sm text-red-300">
            {w}
          </p>
        ))}
      </section>
    )
  }
  return (
    <section className="flex flex-col gap-4">
      <div className={card}>
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">
              {r.origin} → {r.destination}
            </h2>
            <p className="text-sm text-slate-400">
              {r.start_date} to {r.end_date} · {r.travellers} traveller{r.travellers === 1 ? '' : 's'}
            </p>
          </div>
          <DownloadButton plan={plan} />
        </div>
        <div className="mt-3">
          <Flights outbound={plan.outbound} inbound={plan.inbound} travellers={r.travellers ?? 1} />
        </div>
        {plan.hotel && (
          <p className="mt-3 text-sm text-slate-300">
            🏨 {plan.hotel.hotel.name} ({plan.hotel.hotel.area}) · {plan.hotel.nights} nights · {inr(plan.hotel.total_inr)}
          </p>
        )}
        {plan.budget && (
          <div className="mt-3">
            <BudgetBar b={plan.budget} />
          </div>
        )}
        {plan.review && (
          <div className="mt-3 text-sm">
            <p className={plan.review.passed ? 'text-emerald-400' : 'text-amber-300'}>
              {plan.review.passed ? '✓ Checked by the critic' : '⚠ Critic found problems it could not fix'}
              {plan.review.rounds > 0 && ` after ${plan.review.rounds} revision round(s)`}
            </p>
            {!plan.review.passed && plan.review.reason && (
              <p className="mt-0.5 text-xs text-amber-200/80">{plan.review.reason}</p>
            )}
          </div>
        )}
      </div>
      <MapView days={plan.days} />
      {plan.usage && (
        <p className="text-xs text-slate-500">
          {(plan.usage.input_tokens + plan.usage.output_tokens).toLocaleString('en-IN')} tokens · {plan.usage.latency_s}s ·
          ${plan.usage.cost_usd.toFixed(4)}
        </p>
      )}
      <ol className="grid gap-3 xl:grid-cols-2">
        {plan.days.map((d, i) => (
          <DayCard key={d.date} day={d} n={i + 1} onEdit={onEdit} directions={directionsUrl(plan, i)} busy={busy} />
        ))}
      </ol>
      {plan.warnings.length > 0 && (
        <details className={`${card} text-sm`}>
          <summary className="cursor-pointer text-slate-400">Agent notes ({plan.warnings.length})</summary>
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
