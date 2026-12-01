import { parseMessage, resumeTrip, splitEvents, streamEvents } from './api'
import type { TripEvent } from './types'

function sseResponse(chunks: string[]) {
  const enc = new TextEncoder()
  const body = new ReadableStream({
    start(c) {
      chunks.forEach((x) => c.enqueue(enc.encode(x)))
      c.close()
    },
  })
  return new Response(body, { status: 200, headers: { 'content-type': 'text/event-stream' } })
}

afterEach(() => vi.restoreAllMocks())

test('splitEvents returns complete events and keeps the unfinished part', () => {
  const { events, rest } = splitEvents('data: {"type":"started","thread_id":"a"}\n\ndata: {"type":"st')
  expect(events).toEqual([{ type: 'started', thread_id: 'a' }])
  expect(rest).toBe('data: {"type":"st')
})

test('streamEvents handles events split across network chunks', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    sseResponse(['data: {"type":"started","thread_id":"a"}\n\nda', 'ta: {"type":"error","message":"x"}\n\n']),
  )
  const seen: TripEvent[] = []
  await streamEvents('/api/trips', {}, (e) => seen.push(e))
  expect(seen.map((e) => e.type)).toEqual(['started', 'error'])
})

test('streamEvents turns an HTTP error into an error event', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json({ detail: 'Missing: budget_inr' }, { status: 422 }))
  const seen: TripEvent[] = []
  await streamEvents('/api/trips', {}, (e) => seen.push(e))
  expect(seen).toEqual([{ type: 'error', message: 'Missing: budget_inr' }])
})

test('resumeTrip sends the chosen hotel, or a plain approval', async () => {
  const spy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => sseResponse([]))
  await resumeTrip('t1', 'Colva Beach Retreat', () => {})
  await resumeTrip('t1', null, () => {})
  expect(spy.mock.calls[0][0]).toBe('/api/trips/t1/resume')
  expect(JSON.parse(spy.mock.calls[0][1]!.body as string)).toEqual({ hotel: 'Colva Beach Retreat' })
  expect(JSON.parse(spy.mock.calls[1][1]!.body as string)).toEqual({ approve: true })
})

test('parseMessage throws the server detail on failure', async () => {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json({ detail: 'model down' }, { status: 502 }))
  await expect(parseMessage('hi', null)).rejects.toThrow('model down')
})

test('editPlan sends the plan with a message or ops', async () => {
  const { editPlan } = await import('./api')
  const { PLAN } = await import('./fixtures')
  const spy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => Response.json({ plan: PLAN, reply: 'ok' }))
  await editPlan(PLAN, { message: 'add x on day 1' })
  await editPlan(PLAN, { ops: [{ op: 'remove', day: 1, name: 'x' }] })
  expect(spy.mock.calls[0][0]).toBe('/api/plan/edit')
  expect(JSON.parse(spy.mock.calls[0][1]!.body as string)).toMatchObject({ message: 'add x on day 1' })
  expect(JSON.parse(spy.mock.calls[1][1]!.body as string).ops).toEqual([{ op: 'remove', day: 1, name: 'x' }])
})
