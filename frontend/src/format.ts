import type { DayPlan, Flight, TripPlan, TripRequest } from './types'

export const inr = (n: number) => `₹${n.toLocaleString('en-IN')}`

export const agentOf = (node: string) => node.replace('revise_', '')

export function summarise(r: TripRequest): string {
  const who = r.travellers === 1 ? '1 traveller' : `${r.travellers} travellers`
  const likes = r.interests.length ? `, into ${r.interests.join(', ')}` : ''
  return `${r.origin} → ${r.destination}, ${r.start_date} to ${r.end_date}, ${who}, budget ${inr(r.budget_inr ?? 0)}${likes}.`
}

export type Pin = { day: number; name: string; lat: number; lon: number }

export function pinsFor(days: DayPlan[]): Pin[] {
  return days.flatMap((d, i) =>
    d.activities
      .filter((a) => a.lat != null && a.lon != null)
      .map((a) => ({ day: i + 1, name: a.name, lat: a.lat!, lon: a.lon! })),
  )
}

/** "17:30" from an ISO datetime; "+1" when it lands on a later day than it left. */
export function clock(iso: string): string {
  return iso.slice(11, 16)
}

export function duration(depart: string, arrive: string): string {
  const mins = Math.round((Date.parse(arrive) - Date.parse(depart)) / 60000)
  return `${Math.floor(mins / 60)}h ${String(mins % 60).padStart(2, '0')}m`
}

type Stop = { name: string; lat?: number | null; lon?: number | null }

const where = (s: Stop, city: string) => (s.lat != null && s.lon != null ? `${s.lat},${s.lon}` : `${s.name}, ${city}`)

/** Google Maps driving directions for one day: hotel → places in plan order → back to the hotel. */
export function directionsUrl(plan: TripPlan, dayIndex: number): string {
  const city = plan.request.destination ?? ''
  const places: Stop[] = plan.days[dayIndex].activities
  const hotel: Stop | null = plan.hotel ? { name: plan.hotel.hotel.name } : null
  const stops = hotel ? [hotel, ...places, hotel] : places
  const url = new URL('https://www.google.com/maps/dir/')
  url.searchParams.set('api', '1')
  url.searchParams.set('origin', where(stops[0], city))
  url.searchParams.set('destination', where(stops[stops.length - 1], city))
  const mid = stops.slice(1, -1).map((s) => where(s, city))
  if (mid.length) url.searchParams.set('waypoints', mid.join('|'))
  url.searchParams.set('travelmode', 'driving')
  return url.toString()
}

/** Same id the backend uses for an offered flight (a flight number can fly at different times). */
export const flightKey = (f: { flight_no: string; depart: string }) => `${f.flight_no}@${f.depart}`

const ICONS = { flight: '✈', bus: '🚌', shared_taxi: '🚙', cab: '🚕' }
export const modeIcon = (f: Flight) => ICONS[f.mode ?? 'flight']

/** "non-stop", "1 stop", or for road trips "84 km by road". */
export function legDetail(f: Flight): string {
  if (f.mode && f.mode !== 'flight') return `${f.distance_km} km by road`
  return f.stops ? `${f.stops} stop${f.stops > 1 ? 's' : ''}` : 'non-stop'
}
