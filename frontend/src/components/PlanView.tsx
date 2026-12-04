import { useState, type FormEvent } from 'react'
import { downloadPlanPdf } from '../api'
import { directionsUrl, inr, modeIcon } from '../format'
import type { Budget, DayPlan, EditOp, TripPlan } from '../types'
import { Flights } from './Flights'
import { MapView } from './MapView'

const PARTS: [keyof Budget, string, string][] = [
  ['flights_inr', 'Travel', 'bg-sky'],
  ['hotel_inr', 'Hotel', 'bg-[#b39dff]'],
  ['activities_inr', 'Activities', 'bg-[#ff9ec7]'],
  ['food_inr', 'Food', 'bg-[#9fe3d2]'],
]

const card = 'rounded-2xl border border-line bg-card p-4'

function BudgetBar({ b }: { b: Budget }) {
  const scale = Math.max(b.total_inr, b.budget_inr)
  return (
    <div>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-raised" role="img" aria-label="Budget breakdown">
        {PARTS.map(([key, , colour]) => (
          <div key={key} className={colour} style={{ width: `${((b[key] as number) / scale) * 100}%` }} />
        ))}
      </div>
      <ul className="num mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[13px] text-ink-2">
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
    <div>
      <button
        onClick={download}
        disabled={state === 'busy'}
        className="w-full rounded-lg border border-line px-3 py-2 text-[13px] font-medium text-ink hover:bg-raised disabled:opacity-40"
      >
        {state === 'busy' ? 'Preparing…' : '⬇ Download PDF'}
      </button>
      {state !== 'idle' && state !== 'busy' && <p className="mt-1 text-[13px] text-bad">{state}</p>}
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
      <h3 className="num font-semibold">
        Day {n} · {day.date}{' '}
        <span className={`ml-1 text-[13px] font-normal ${day.weather === 'rain' ? 'text-sky' : 'text-ink-2'}`}>
          {day.weather === 'rain' ? '🌧 rain' : `☀ ${day.weather}`}
        </span>
      </h3>
      <ul className="mt-2 flex flex-col">
        {day.activities.map((a) => (
          <li key={a.name} className="flex items-center justify-between gap-2 border-t border-line/60 py-1.5 first:border-t-0">
            <span>
              {a.name}{' '}
              <span className="num text-[13px] text-ink-3">
                · {a.source?.startsWith('user:') ? 'added by you' : `${a.area} · ${a.outdoor ? 'outdoor' : 'indoor'}`}
                {a.cost_inr > 0 && ` · ${inr(a.cost_inr)}`}
              </span>
            </span>
            {onEdit && (
              <button
                onClick={() => onEdit([{ op: 'remove', day: n, name: a.name }])}
                disabled={busy}
                aria-label={`Remove ${a.name} from day ${n}`}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-lg text-ink-3 hover:bg-raised hover:text-bad disabled:opacity-40"
              >
                ×
              </button>
            )}
          </li>
        ))}
        {!day.activities.length && <li className="text-ink-3">Nothing planned yet</li>}
      </ul>
      {day.note && <p className="mt-2 text-[13px] italic text-ink-3">{day.note}</p>}
      {directions && day.activities.length > 0 && (
        <a
          href={directions}
          target="_blank"
          rel="noreferrer"
          aria-label={`Open turn-by-turn directions for day ${n} in Google Maps`}
          className="mt-3 inline-flex items-center rounded-lg border border-sky/40 px-3 py-2 text-[13px] font-medium text-sky hover:bg-sky/10"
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
            className="min-w-0 flex-1 rounded-lg border border-line bg-night px-3 py-2 text-[14px] placeholder:text-ink-3"
          />
          <button
            type="submit"
            disabled={busy || !name.trim()}
            className="rounded-lg bg-raised px-3 py-2 text-[14px] font-medium hover:bg-line disabled:opacity-40"
          >
            Add
          </button>
        </form>
      )}
    </li>
  )
}

/** The signature: the plan's header is a boarding pass — route, travel and stay on the ticket, cost on the stub. */
function TripTicket({ plan }: { plan: TripPlan }) {
  const r = plan.request
  const b = plan.budget
  const people = `${r.travellers} traveller${r.travellers === 1 ? '' : 's'}`
  return (
    <div className="relative grid overflow-hidden rounded-2xl border border-line bg-card md:grid-cols-[1fr_13rem]">
      <div className="flex flex-col gap-4 p-5">
        <div>
          <p className="text-[12px] font-semibold uppercase tracking-[0.14em] text-ink-3">Your trip</p>
          <h2
            aria-label={`${r.origin} → ${r.destination}`}
            className="mt-1 flex flex-wrap items-center gap-x-3 text-[28px] leading-tight font-semibold"
          >
            <span>{r.origin}</span>
            <span aria-hidden className="flex min-w-16 flex-1 items-center gap-2 text-sky">
              <span className="h-px flex-1 border-t-2 border-dashed border-sky/50" />
              <span className="text-xl">{plan.outbound ? modeIcon(plan.outbound) : '✈'}</span>
              <span className="h-px flex-1 border-t-2 border-dashed border-sky/50" />
            </span>
            <span>{r.destination}</span>
          </h2>
          <p className="num mt-1 text-ink-2">
            {r.start_date} to {r.end_date} · {people}
          </p>
        </div>
        <Flights outbound={plan.outbound} inbound={plan.inbound} travellers={r.travellers ?? 1} />
        {plan.hotel && (
          <p className="num text-ink-2">
            🏨 {plan.hotel.hotel.name} ({plan.hotel.hotel.area}) · {plan.hotel.nights} nights · {inr(plan.hotel.total_inr)}
          </p>
        )}
        {b && <BudgetBar b={b} />}
        {plan.review && (
          <div className="text-[14px]">
            <p className={plan.review.passed ? 'text-ok' : 'text-warn'}>
              {plan.review.passed ? '✓ Checked by the critic' : '⚠ Critic found problems it could not fix'}
              {plan.review.rounds > 0 && ` after ${plan.review.rounds} revision round(s)`}
            </p>
            {!plan.review.passed && plan.review.reason && (
              <p className="mt-0.5 text-[13px] text-warn">{plan.review.reason}</p>
            )}
          </div>
        )}
      </div>
      {/* Stub: a perforated edge, then what it costs */}
      <div className="relative flex flex-col justify-between gap-4 border-t-2 border-dashed border-line bg-raised/40 p-5 md:border-t-0 md:border-l-2">
        <span aria-hidden className="absolute -top-3 -left-3 hidden h-6 w-6 rounded-full bg-night md:block" />
        <span aria-hidden className="absolute -bottom-3 -left-3 hidden h-6 w-6 rounded-full bg-night md:block" />
        {b && (
          <div className="num">
            <p className="text-[12px] font-semibold uppercase tracking-[0.14em] text-ink-3">Total</p>
            <p className="text-[26px] font-semibold leading-tight">{inr(b.total_inr)}</p>
            <p className="text-[13px] text-ink-2">of {inr(b.budget_inr)}</p>
            <p className={`mt-2 text-[14px] font-medium ${b.within_budget ? 'text-ok' : 'text-bad'}`}>
              <span aria-hidden>{b.within_budget ? '✓ ' : '! '}</span>
              <span>{b.within_budget ? `${inr(b.remaining_inr)} left` : `over by ${inr(-b.remaining_inr)}`}</span>
            </p>
          </div>
        )}
        <DownloadButton plan={plan} />
      </div>
    </div>
  )
}

export function PlanView({ plan, onEdit, busy }: { plan: TripPlan; onEdit?: (ops: EditOp[]) => void; busy?: boolean }) {
  if (!plan.days.length) {
    return (
      <section className="rounded-xl border border-bad/40 bg-card p-4">
        <h2 className="font-semibold">Couldn't plan this trip</h2>
        {plan.warnings.map((w, i) => (
          <p key={i} className="text-sm text-bad">
            {w}
          </p>
        ))}
      </section>
    )
  }
  return (
    <section className="flex flex-col gap-4">
      <TripTicket plan={plan} />
      <MapView days={plan.days} />
      {plan.usage && (
        <p className="num text-[13px] text-ink-3">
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
          <summary className="cursor-pointer text-ink-2">Agent notes ({plan.warnings.length})</summary>
          <ul className="mt-2 flex flex-col gap-1 text-[13px] text-ink-3">
            {plan.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
