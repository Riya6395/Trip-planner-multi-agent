import { render, screen } from '@testing-library/react'
import { APPROVAL } from '../fixtures'
import { FlightRow, Flights } from './Flights'

test('shows route, times, duration, stops and airline', () => {
  render(<FlightRow label="Outbound" f={APPROVAL.outbound} travellers={1} />)
  expect(screen.getByText('Hyderabad')).toBeInTheDocument()
  expect(screen.getByText('Goa')).toBeInTheDocument()
  expect(screen.getByText('17:30')).toBeInTheDocument()
  expect(screen.getByText('18:45')).toBeInTheDocument()
  expect(screen.getByText('1h 15m')).toBeInTheDocument()
  expect(screen.getByText('✈ Akasa Air QP 1327')).toBeInTheDocument()
  expect(screen.getByText('Outbound · 2027-01-10')).toBeInTheDocument()
})

test('price for one traveller', () => {
  render(<FlightRow label="Outbound" f={APPROVAL.outbound} travellers={1} />)
  expect(screen.getByText('₹3,900 per person')).toBeInTheDocument()
})

test('price for a group shows the total', () => {
  render(<FlightRow label="Outbound" f={APPROVAL.outbound} travellers={3} />)
  expect(screen.getByText('₹3,900 per person · ₹11,700 for 3')).toBeInTheDocument()
})

test('missing flight is called out', () => {
  render(<Flights outbound={null} inbound={APPROVAL.inbound} travellers={1} />)
  expect(screen.getByText('Outbound: no flight found')).toBeInTheDocument()
  expect(screen.getByText('Return · 2027-01-11')).toBeInTheDocument()
})

const ROAD = {
  ...APPROVAL.outbound!,
  airline: 'Uttarakhand Transport',
  flight_no: 'Ordinary bus',
  origin: 'Kashipur',
  destination: 'Bhimtal',
  depart: '2027-04-10T06:00:00',
  arrive: '2027-04-10T08:54:00',
  price_inr: 134,
  mode: 'bus' as const,
  distance_km: 84,
}

test('road options show the mode and road distance instead of stops', () => {
  render(<FlightRow label="Outbound" f={ROAD} travellers={2} />)
  expect(screen.getByText('🚌 Uttarakhand Transport Ordinary bus')).toBeInTheDocument()
  expect(screen.getByText('84 km by road')).toBeInTheDocument()
  expect(screen.getByText('2h 54m')).toBeInTheDocument()
  expect(screen.queryByText('non-stop')).not.toBeInTheDocument()
})

test('a flight into the nearest airport shows the transfer note', () => {
  const via = { ...APPROVAL.outbound!, note: 'lands at Pantnagar (PGH), then 55 km by taxi' }
  render(<FlightRow label="Outbound" f={via} travellers={1} />)
  expect(screen.getByText('lands at Pantnagar (PGH), then 55 km by taxi')).toBeInTheDocument()
})
