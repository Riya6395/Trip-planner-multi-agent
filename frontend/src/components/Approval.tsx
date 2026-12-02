import { useState } from 'react'
import { clock, duration, flightKey, inr, legDetail, modeIcon } from '../format'
import type { Approval as ApprovalData, Choice, Flight } from '../types'

function FlightOptions({
  leg,
  label,
  options,
  current,
  value,
  onChange,
  travellers,
}: {
  leg: 'outbound' | 'inbound'
  label: string
  options: Flight[]
  current: Flight | null
  value: string | null
  onChange: (key: string) => void
  travellers: number
}) {
  if (!options.length)
    return <p className="text-sm text-amber-300">{label}: {current ? 'only one flight found' : 'no flight found'}</p>
  const first = options[0]
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className="mb-1 text-sm font-medium">
        {label}: {first.origin} → {first.destination} · {first.depart.slice(0, 10)}
      </legend>
      {options.map((f) => {
        const key = flightKey(f)
        const agentsPick = current != null && key === flightKey(current)
        return (
          <label
            key={key}
            className={`flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-sm ${
              value === key ? 'border-sky-500/70 bg-sky-500/10' : 'border-slate-800 hover:border-slate-600'
            }`}
          >
            <input
              type="radio"
              name={leg}
              value={key}
              checked={value === key}
              onChange={() => onChange(key)}
              className="accent-sky-500"
            />
            <span className="w-24 shrink-0 font-medium">
              {clock(f.depart)} → {clock(f.arrive)}
            </span>
            <span className="min-w-0 flex-1 truncate text-slate-300">
              {modeIcon(f)} {f.airline} {f.flight_no}
              <span className="text-xs text-slate-500">
                {' '}· {duration(f.depart, f.arrive)} · {legDetail(f)}
              </span>
              {agentsPick && <span className="ml-1 text-xs text-emerald-400">(agent's pick)</span>}
              {f.note && <span className="block text-xs text-sky-300">{f.note}</span>}
            </span>
            <span className="shrink-0 text-right">
              {inr(f.price_inr)}
              {travellers > 1 && <span className="block text-xs text-slate-500">{inr(f.price_inr * travellers)} total</span>}
            </span>
          </label>
        )
      })}
    </fieldset>
  )
}

export function Approval({
  approval,
  travellers,
  onDecide,
  busy,
}: {
  approval: ApprovalData
  travellers: number
  onDecide: (choice: Choice) => void
  busy?: boolean
}) {
  const agentHotel = approval.hotel?.hotel.name ?? null
  const agentOut = approval.outbound ? flightKey(approval.outbound) : null
  const agentIn = approval.inbound ? flightKey(approval.inbound) : null
  const [hotel, setHotel] = useState<string | null>(agentHotel)
  const [outbound, setOutbound] = useState<string | null>(agentOut)
  const [inbound, setInbound] = useState<string | null>(agentIn)
  const rainy = approval.weather.filter((w) => w.condition === 'rain').length
  const nights = approval.hotel?.nights ?? 0

  function approve() {
    // Send only what the traveller changed; everything else stays the agents' pick.
    const choice: Choice = {}
    if (hotel && hotel !== agentHotel) choice.hotel = hotel
    if (outbound && outbound !== agentOut) choice.outbound = outbound
    if (inbound && inbound !== agentIn) choice.inbound = inbound
    onDecide(choice)
  }

  return (
    <section className="flex flex-col gap-4 rounded-xl border-2 border-emerald-500/60 bg-slate-900 p-4">
      <h2 className="font-semibold">Choose how you travel and where you stay</h2>
      <FlightOptions
        leg="outbound"
        label="Outbound"
        options={approval.outbound_options ?? []}
        current={approval.outbound}
        value={outbound}
        onChange={setOutbound}
        travellers={travellers}
      />
      <FlightOptions
        leg="inbound"
        label="Return"
        options={approval.inbound_options ?? []}
        current={approval.inbound}
        value={inbound}
        onChange={setInbound}
        travellers={travellers}
      />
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
                checked={hotel === h.name}
                onChange={() => setHotel(h.name)}
                className="accent-emerald-500"
              />
              <span>
                {h.name} · {h.area} · ★{h.rating} · {inr(h.price_per_night_inr)}/night
                {h.name === agentHotel && <span className="ml-1 text-emerald-400">(agent's pick)</span>}
              </span>
            </label>
          ))}
        </fieldset>
      )}
      <button
        onClick={approve}
        disabled={busy}
        className="self-start rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-40"
      >
        Approve and build itinerary
      </button>
    </section>
  )
}
