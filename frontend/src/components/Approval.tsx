import { useState } from 'react'
import { inr } from '../format'
import type { Approval as ApprovalData } from '../types'
import { Flights } from './Flights'

export function Approval({
  approval,
  travellers,
  onDecide,
  busy,
}: {
  approval: ApprovalData
  travellers: number
  onDecide: (hotel: string | null) => void
  busy?: boolean
}) {
  const current = approval.hotel?.hotel.name ?? null
  const [choice, setChoice] = useState<string | null>(current)
  const rainy = approval.weather.filter((w) => w.condition === 'rain').length
  const nights = approval.hotel?.nights ?? 0

  return (
    <section className="flex flex-col gap-3 rounded-xl border-2 border-emerald-500/60 bg-slate-900 p-4">
      <h2 className="font-semibold">Check flights and hotel</h2>
      <Flights outbound={approval.outbound} inbound={approval.inbound} travellers={travellers} />
      <p className="text-sm text-slate-400">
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
                className="accent-emerald-500"
              />
              <span>
                {h.name} · {h.area} · ★{h.rating} · {inr(h.price_per_night_inr)}/night
                {h.name === current && <span className="ml-1 text-emerald-400">(agent's pick)</span>}
              </span>
            </label>
          ))}
        </fieldset>
      )}
      <button
        onClick={() => onDecide(choice === current ? null : choice)}
        disabled={busy}
        className="self-start rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
      >
        Approve and build itinerary
      </button>
    </section>
  )
}
