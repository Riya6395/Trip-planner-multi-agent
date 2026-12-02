import { clock, duration, inr, legDetail, modeIcon } from '../format'
import type { Flight } from '../types'

export function FlightRow({ label, f, travellers }: { label: string; f: Flight | null; travellers: number }) {
  if (!f) {
    return (
      <div className="rounded-lg border border-amber-500/40 p-3 text-sm text-amber-300">{label}: no flight found</div>
    )
  }
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3">
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span>
          {label} · {f.depart.slice(0, 10)}
        </span>
        <span>
          {modeIcon(f)} {f.airline} {f.flight_no}
        </span>
      </div>
      <div className="mt-1 flex items-center gap-3">
        <div>
          <p className="text-lg font-semibold">{clock(f.depart)}</p>
          <p className="text-xs text-slate-400">{f.origin}</p>
        </div>
        <div className="flex-1 text-center text-xs text-slate-500">
          <p>{duration(f.depart, f.arrive)}</p>
          <div className="my-1 h-px bg-slate-700" />
          <p>{legDetail(f)}</p>
        </div>
        <div className="text-right">
          <p className="text-lg font-semibold">{clock(f.arrive)}</p>
          <p className="text-xs text-slate-400">{f.destination}</p>
        </div>
      </div>
      {f.note && <p className="mt-1 text-xs text-sky-300">{f.note}</p>}
      <p className="mt-1 text-right text-xs text-slate-400">
        {inr(f.price_inr)} per person{travellers > 1 && ` · ${inr(f.price_inr * travellers)} for ${travellers}`}
      </p>
    </div>
  )
}

export function Flights({ outbound, inbound, travellers }: { outbound: Flight | null; inbound: Flight | null; travellers: number }) {
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <FlightRow label="Outbound" f={outbound} travellers={travellers} />
      <FlightRow label="Return" f={inbound} travellers={travellers} />
    </div>
  )
}
