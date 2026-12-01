import { useState } from 'react'
import { inr } from '../format'
import type { Approval as ApprovalData, Flight } from '../types'

function FlightLine({ label, f }: { label: string; f: Flight | null }) {
  if (!f) return <p className="text-sm text-amber-700">{label}: no flight found</p>
  const time = f.depart.slice(11, 16)
  return (
    <p className="text-sm">
      <span className="font-medium">{label}:</span> {f.airline} {f.flight_no}, {f.depart.slice(0, 10)} {time},{' '}
      {f.stops ? `${f.stops} stop` : 'non-stop'}, {inr(f.price_inr)} per person
    </p>
  )
}

export function Approval({
  approval,
  onDecide,
  busy,
}: {
  approval: ApprovalData
  onDecide: (hotel: string | null) => void
  busy?: boolean
}) {
  const current = approval.hotel?.hotel.name ?? null
  const [choice, setChoice] = useState<string | null>(current)
  const rainy = approval.weather.filter((w) => w.condition === 'rain').length
  const nights = approval.hotel?.nights ?? 0

  return (
    <section className="flex flex-col gap-3 rounded-xl border-2 border-emerald-400 bg-white p-4">
      <h2 className="font-semibold">Check flights and hotel</h2>
      <FlightLine label="Outbound" f={approval.outbound} />
      <FlightLine label="Return" f={approval.inbound} />
      <p className="text-sm text-slate-600">
        Weather: {rainy ? `${rainy} rainy day(s); indoor plans will be used then` : 'dry all trip'}
      </p>
      {approval.hotel_options.length > 0 && (
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 text-sm font-medium">Hotel ({nights} nights)</legend>
          {approval.hotel_options.map((h) => (
            <label key={h.name} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="hotel"
                value={h.name}
                checked={choice === h.name}
                onChange={() => setChoice(h.name)}
              />
              <span>
                {h.name} · {h.area} · ★{h.rating} · {inr(h.price_per_night_inr)}/night
                {h.name === current && <span className="ml-1 text-emerald-700">(agent's pick)</span>}
              </span>
            </label>
          ))}
        </fieldset>
      )}
      <button
        onClick={() => onDecide(choice === current ? null : choice)}
        disabled={busy}
        className="self-start rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
      >
        Approve and build itinerary
      </button>
    </section>
  )
}
