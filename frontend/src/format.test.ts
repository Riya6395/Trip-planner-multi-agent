import { agentOf, inr, summarise } from './format'
import { REQUEST } from './fixtures'

test('inr uses Indian digit grouping', () => {
  expect(inr(150000)).toBe('₹1,50,000')
  expect(inr(0)).toBe('₹0')
})

test('agentOf maps revision nodes to their agent', () => {
  expect(agentOf('revise_hotel')).toBe('hotel')
  expect(agentOf('critic')).toBe('critic')
})

test('summarise describes the trip', () => {
  expect(summarise(REQUEST)).toBe('Goa, 2027-01-10 → 2027-01-11, 2 travellers, budget ₹60,000, into beaches.')
})

test('summarise handles one traveller and no interests', () => {
  expect(summarise({ ...REQUEST, travellers: 1, interests: [] })).toBe(
    'Goa, 2027-01-10 → 2027-01-11, 1 traveller, budget ₹60,000.',
  )
})

test('pinsFor numbers places by day and skips ones without coordinates', async () => {
  const { pinsFor } = await import('./format')
  const { PLAN } = await import('./fixtures')
  const days = [{ ...PLAN.days[0], activities: [{ ...PLAN.days[0].activities[0], lat: 1, lon: 2 }] }, PLAN.days[1]]
  expect(pinsFor(days)).toEqual([{ day: 1, name: 'Goa State Museum', lat: 1, lon: 2 }])
})
