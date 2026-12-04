import type { Choice, EditOp, EditResult, ParseResult, TripEvent, TripPlan, TripRequest } from './types'
import { getUserId } from './user'

const headers = () => ({ 'Content-Type': 'application/json', 'X-User-Id': getUserId() })

export async function parseMessage(
  message: string,
  draft: TripRequest | null,
  awaitingConfirm = false,
  lastTopic: string | null = null,
): Promise<ParseResult> {
  const res = await fetch('/api/parse', {
    method: 'POST',
    headers: headers(),
    body: JSON.stringify({ message, draft, awaiting_confirm: awaitingConfirm, last_topic: lastTopic }),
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

export const resumeTrip = (threadId: string, choice: Choice, onEvent: (e: TripEvent) => void) =>
  streamEvents(`/api/trips/${threadId}/resume`, Object.keys(choice).length ? choice : { approve: true }, onEvent)

/** Change a finished plan: by chat message (the model reads it) or exact ops (from buttons). */
export async function editPlan(plan: TripPlan, change: { message: string } | { ops: EditOp[] }): Promise<EditResult> {
  const res = await fetch('/api/plan/edit', { method: 'POST', headers: headers(), body: JSON.stringify({ plan, ...change }) })
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Request failed (${res.status})`)
  return res.json()
}

/** Ask the backend for the plan as a PDF and save it (file name comes from the server). */
export async function downloadPlanPdf(plan: TripPlan): Promise<void> {
  const res = await fetch('/api/plan/pdf', { method: 'POST', headers: headers(), body: JSON.stringify(plan) })
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `Download failed (${res.status})`)
  const name = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')?.[1] ?? 'trip-plan.pdf'
  const url = URL.createObjectURL(await res.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.append(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
