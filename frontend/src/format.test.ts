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
  expect(summarise(REQUEST)).toBe('Hyderabad → Goa, 2027-01-10 to 2027-01-11, 2 travellers, budget ₹60,000, into beaches.')
})

test('summarise handles one traveller and no interests', () => {
  expect(summarise({ ...REQUEST, travellers: 1, interests: [] })).toBe(
    'Hyderabad → Goa, 2027-01-10 to 2027-01-11, 1 traveller, budget ₹60,000.',
  )
})

test('pinsFor numbers places by day and skips ones without coordinates', async () => {
  const { pinsFor } = await import('./format')
  const { PLAN } = await import('./fixtures')
  const days = [{ ...PLAN.days[0], activities: [{ ...PLAN.days[0].activities[0], lat: 1, lon: 2 }] }, PLAN.days[1]]
  expect(pinsFor(days)).toEqual([{ day: 1, name: 'Goa State Museum', lat: 1, lon: 2 }])
})

test('clock and duration read flight times', async () => {
  const { clock, duration } = await import('./format')
  expect(clock('2027-01-10T17:30:00')).toBe('17:30')
  expect(duration('2027-01-10T21:40:00', '2027-01-11T07:40:00')).toBe('10h 00m')
  expect(duration('2027-01-10T06:10:00', '2027-01-10T07:25:00')).toBe('1h 15m')
})

describe('directionsUrl', () => {
  const withCoords = async () => {
    const { PLAN } = await import('./fixtures')
    const museum = { ...PLAN.days[0].activities[0], lat: 15.5, lon: 73.83 }
    const fort = { ...PLAN.days[0].activities[0], name: 'Fort', lat: 15.49, lon: 73.77 }
    return { ...PLAN, days: [{ ...PLAN.days[0], activities: [museum, fort] }, PLAN.days[1]] }
  }

  test('starts and ends at the hotel, by name', async () => {
    const { directionsUrl } = await import('./format')
    const url = new URL(directionsUrl(await withCoords(), 0))
    expect(url.origin + url.pathname).toBe('https://www.google.com/maps/dir/')
    expect(url.searchParams.get('origin')).toBe('Panjim Inn Heritage, Goa')
    expect(url.searchParams.get('destination')).toBe('Panjim Inn Heritage, Goa')
    expect(url.searchParams.get('travelmode')).toBe('driving')
  })

  test('visits the day\'s places in plan order, by coordinates', async () => {
    const { directionsUrl } = await import('./format')
    expect(new URL(directionsUrl(await withCoords(), 0)).searchParams.get('waypoints')).toBe('15.5,73.83|15.49,73.77')
  })

  test('places without coordinates go by name and city', async () => {
    const { directionsUrl } = await import('./format')
    const { PLAN } = await import('./fixtures')
    expect(new URL(directionsUrl(PLAN, 1)).searchParams.get('waypoints')).toBe('Baga Beach, Goa')
  })

  test('day trip without hotel goes from first to last place', async () => {
    const { directionsUrl } = await import('./format')
    const url = new URL(directionsUrl({ ...(await withCoords()), hotel: null }, 0))
    expect(url.searchParams.get('origin')).toBe('15.5,73.83')
    expect(url.searchParams.get('destination')).toBe('15.49,73.77')
    expect(url.searchParams.get('waypoints')).toBeNull()
  })
})

test('flightKey matches the backend id', async () => {
  const { flightKey } = await import('./format')
  expect(flightKey({ flight_no: 'AI 805 / IX 1101', depart: '2027-01-10T09:00:00' })).toBe('AI 805 / IX 1101@2027-01-10T09:00:00')
})

test('legDetail and modeIcon describe flights and road trips', async () => {
  const { legDetail, modeIcon } = await import('./format')
  const { APPROVAL } = await import('./fixtures')
  const f = APPROVAL.outbound!
  expect([legDetail(f), modeIcon(f)]).toEqual(['non-stop', '✈'])
  expect(legDetail({ ...f, stops: 2 })).toBe('2 stops')
  expect([legDetail({ ...f, mode: 'cab', distance_km: 84 }), modeIcon({ ...f, mode: 'cab' })]).toEqual(['84 km by road', '🚕'])
  expect(modeIcon({ ...f, mode: 'shared_taxi' })).toBe('🚙')
})
