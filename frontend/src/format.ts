import type { DayPlan, TripRequest } from './types'

export const inr = (n: number) => `₹${n.toLocaleString('en-IN')}`

export const agentOf = (node: string) => node.replace('revise_', '')

export function summarise(r: TripRequest): string {
  const who = r.travellers === 1 ? '1 traveller' : `${r.travellers} travellers`
  const likes = r.interests.length ? `, into ${r.interests.join(', ')}` : ''
  return `${r.destination}, ${r.start_date} → ${r.end_date}, ${who}, budget ${inr(r.budget_inr ?? 0)}${likes}.`
}

export type Pin = { day: number; name: string; lat: number; lon: number }

export function pinsFor(days: DayPlan[]): Pin[] {
  return days.flatMap((d, i) =>
    d.activities
      .filter((a) => a.lat != null && a.lon != null)
      .map((a) => ({ day: i + 1, name: a.name, lat: a.lat!, lon: a.lon! })),
  )
}
