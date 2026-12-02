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

test('resumeTrip sends the choices, or a plain approval', async () => {
  const spy = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => sseResponse([]))
  await resumeTrip('t1', { hotel: 'Colva Beach Retreat' }, () => {})
  await resumeTrip('t1', {}, () => {})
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

describe('downloadPlanPdf', () => {
  test('saves the PDF under the name the server gives', async () => {
    const { downloadPlanPdf } = await import('./api')
    const { PLAN } = await import('./fixtures')
    const pdf = new Response(new Blob(['%PDF-1.3'], { type: 'application/pdf' }), {
      headers: { 'Content-Disposition': 'attachment; filename="trip-goa-2027-01-10.pdf"' },
    })
    const fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(pdf)
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      expect(this.download).toBe('trip-goa-2027-01-10.pdf')
      expect(this.href).toBe('blob:x')
    })
    await downloadPlanPdf(PLAN)
    expect(fetchSpy.mock.calls[0][0]).toBe('/api/plan/pdf')
    expect(JSON.parse(fetchSpy.mock.calls[0][1]!.body as string).request.destination).toBe('Goa')
    expect(click).toHaveBeenCalled()
    expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:x')
  })

  test('falls back to a default file name', async () => {
    const { downloadPlanPdf } = await import('./api')
    const { PLAN } = await import('./fixtures')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(new Blob(['%PDF'])))
    URL.createObjectURL = vi.fn(() => 'blob:y')
    URL.revokeObjectURL = vi.fn()
    let name = ''
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      name = this.download
    })
    await downloadPlanPdf(PLAN)
    expect(name).toBe('trip-plan.pdf')
  })

  test('throws the server message on failure', async () => {
    const { downloadPlanPdf } = await import('./api')
    const { PLAN } = await import('./fixtures')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(Response.json({ detail: 'There is no itinerary to download' }, { status: 422 }))
    await expect(downloadPlanPdf(PLAN)).rejects.toThrow('There is no itinerary to download')
  })
})
