import { getUserId } from './user'

afterEach(() => {
  localStorage.clear()
  vi.restoreAllMocks()
})

test('creates an id and stores it', () => {
  const id = getUserId()
  expect(id).toMatch(/^[0-9a-f-]{36}$/)
  expect(localStorage.getItem('trip-planner-user-id')).toBe(id)
})

test('reuses the stored id', () => {
  localStorage.setItem('trip-planner-user-id', 'known-user')
  expect(getUserId()).toBe('known-user')
})

test('still works when storage is blocked', () => {
  vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
    throw new Error('blocked')
  })
  const a = getUserId()
  expect(a).toMatch(/^[0-9a-f-]{36}$/)
  expect(getUserId()).toBe(a) // same id for the whole page load
})

test('api requests carry the user id header', async () => {
  localStorage.setItem('trip-planner-user-id', 'u-42')
  const spy = vi.spyOn(globalThis, 'fetch').mockResolvedValue(
    Response.json({ request: {}, missing: [], question: null }),
  )
  const { parseMessage } = await import('./api')
  await parseMessage('Goa', null)
  expect((spy.mock.calls[0][1]!.headers as Record<string, string>)['X-User-Id']).toBe('u-42')
})
