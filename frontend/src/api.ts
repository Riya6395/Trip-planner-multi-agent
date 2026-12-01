import type { EditOp, EditResult, ParseResult, TripEvent, TripPlan, TripRequest } from './types'
import { getUserId } from './user'

const headers = () => ({ 'Content-Type': 'application/json', 'X-User-Id': getUserId() })

export async function parseMessage(message: string, draft: TripRequest | null): Promise<ParseResult> {
  const res = await fetch('/api/parse', {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ message, draft }),
  })
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Request failed (${res.status})`)
  return res.json()
}

/** Split a Server-Sent Events buffer into complete events and the unfinished remainder. */
export function splitEvents(buffer: string): { events: TripEvent[]; rest: string } {
  const parts = buffer.split('\n\n')
  const rest = parts.pop() ?? ''
  const events = parts
    .map((p) => p.split('\n').find((line) => line.startsWith('data: ')))
    .filter((line): line is string => Boolean(line))
    .map((line) => JSON.parse(line.slice(6)) as TripEvent)
  return { events, rest }
}

/** POST and read the streamed events (EventSource only supports GET, so we read the body ourselves). */
export async function streamEvents(url: string, body: unknown, onEvent: (e: TripEvent) => void): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify(body),
  })
  if (!res.ok || !res.body) {
    const detail = (await res.json().catch(() => null))?.detail
    onEvent({ type: 'error', message: detail ?? `Request failed (${res.status})` })
    return
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, rest } = splitEvents(buffer)
    buffer = rest
    events.forEach(onEvent)
  }
}

export const startTrip = (req: TripRequest, onEvent: (e: TripEvent) => void) =>
  streamEvents('/api/trips', req, onEvent)

export const resumeTrip = (threadId: string, hotel: string | null, onEvent: (e: TripEvent) => void) =>
  streamEvents(`/api/trips/${threadId}/resume`, hotel ? { hotel } : { approve: true }, onEvent)

/** Change a finished plan: by chat message (the model reads it) or exact ops (from buttons). */
export async function editPlan(plan: TripPlan, change: { message: string } | { ops: EditOp[] }): Promise<EditResult> {
  const res = await fetch('/api/plan/edit', { method: 'POST', headers: headers(), body: JSON.stringify({ plan, ...change }) })
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Request failed (${res.status})`)
  return res.json()
}
