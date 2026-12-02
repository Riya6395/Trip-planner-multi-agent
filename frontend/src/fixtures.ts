import type { Approval, TripPlan, TripRequest } from './types'

export const REQUEST: TripRequest = {
  destination: 'Goa',
  origin: 'Hyderabad',
  start_date: '2027-01-10',
  end_date: '2027-01-11',
  travellers: 2,
  budget_inr: 60000,
  interests: ['beaches'],
  diet: null,
}

const flight = (no: string, date: string) => ({
  airline: 'Akasa Air',
  flight_no: no,
  origin: 'Hyderabad',
  destination: 'Goa',
  depart: `${date}T17:30:00`,
  arrive: `${date}T18:45:00`,
  stops: 0,
  price_inr: 3900,
})

const HOTELS = [
  { name: 'Panjim Inn Heritage', area: 'Panaji', rating: 4.4, price_per_night_inr: 4600 },
  { name: 'Colva Beach Retreat', area: 'Colva', rating: 4.0, price_per_night_inr: 3200 },
]

const OUT = flight('QP 1327', '2027-01-10')
const IN = flight('QP 1328', '2027-01-11')
const CHEAPER_OUT = { ...flight('SG 3011', '2027-01-10'), airline: 'SpiceJet', stops: 1, price_inr: 3300, depart: '2027-01-10T20:15:00', arrive: '2027-01-10T23:00:00' }

export const APPROVAL: Approval = {
  thread_id: 't1',
  outbound: OUT,
  inbound: IN,
  outbound_options: [OUT, CHEAPER_OUT],
  inbound_options: [IN],
  hotel: { hotel: HOTELS[0], nights: 1, rooms: 1, total_inr: 4600 },
  hotel_options: HOTELS,
  weather: [{ date: '2027-01-10', condition: 'rain', temp_c: 27, rain_chance: 0.6 }],
}

const place = (name: string, outdoor: boolean, cost = 0) => ({
  name,
  area: 'Panaji',
  category: 'x',
  cost_inr: cost,
  outdoor,
  matches_interests: true,
})

export const PLAN: TripPlan = {
  request: REQUEST,
  outbound: APPROVAL.outbound,
  inbound: APPROVAL.inbound,
  hotel: APPROVAL.hotel,
  weather: APPROVAL.weather,
  days: [
    { date: '2027-01-10', weather: 'rain', activities: [place('Goa State Museum', false, 20)], cost_inr: 40, note: 'Indoor day.' },
    { date: '2027-01-11', weather: 'sunny', activities: [place('Baga Beach', true)], cost_inr: 0, note: '' },
  ],
  budget: {
    budget_inr: 60000,
    flights_inr: 15600,
    hotel_inr: 4600,
    activities_inr: 40,
    food_inr: 6000,
    total_inr: 26240,
    remaining_inr: 33760,
    within_budget: true,
    suggestion: null,
  },
  review: { passed: true, rounds: 1, issues: [], history: ['Round 1: sent itinerary agent back: rain'] },
  warnings: ['Itinerary agent: moved 2027-01-10 from outdoor to indoor'],
}
