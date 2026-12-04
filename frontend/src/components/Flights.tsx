import { clock, duration, inr, legDetail, modeIcon } from '../format'
import type { Flight } from '../types'

export function FlightRow({ label, f, travellers }: { label: string; f: Flight | null; travellers: number }) {
  if (!f) {
    return (
      <div className="rounded-xl border border-warn/40 p-3 text-[14px] text-warn">{label}: no flight found</div>
    )
  }
  return (
    <div className="num rounded-xl border border-line bg-raised p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-[13px] text-ink-2">
        <span className="font-semibold">
          {label} · {f.depart.slice(0, 10)}
        </span>
        <span>
          {modeIcon(f)} {f.airline} {f.flight_no}
        </span>
      </div>
      <div className="mt-1 flex items-center gap-3">
        <div>
          <p className="text-lg font-semibold">{clock(f.depart)}</p>
          <p className="text-[13px] text-ink-2">{f.origin}</p>
        </div>
        <div className="min-w-20 flex-1 text-center text-[12px] whitespace-nowrap text-ink-3">
          <p>{duration(f.depart, f.arrive)}</p>
          <div className="my-1 border-t border-dashed border-ink-3/60" />
          <p>{legDetail(f)}</p>
        </div>
        <div className="text-right">
          <p className="text-lg font-semibold">{clock(f.arrive)}</p>
          <p className="text-[13px] text-ink-2">{f.destination}</p>
        </div>
      </div>
      {f.note && <p className="mt-1 text-[13px] text-sky">{f.note}</p>}
      <p className="mt-1 text-right text-[13px] text-ink-2">
        {inr(f.price_inr)} per person{travellers > 1 && ` · ${inr(f.price_inr * travellers)} for ${travellers}`}
      </p>
    </div>
  )
}

export function Flights({ outbound, inbound, travellers }: { outbound: Flight | null; inbound: Flight | null; travellers: number }) {
  return (
    // Side by side only when the container (not the window) is wide enough: the ticket body is narrow.
    <div className="@container">
      <div className="grid gap-2 @xl:grid-cols-2">
      <FlightRow label="Outbound" f={outbound} travellers={travellers} />
      <FlightRow label="Return" f={inbound} travellers={travellers} />
      </div>
    </div>
  )
}
