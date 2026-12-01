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
  expect(screen.getByText('Akasa Air QP 1327')).toBeInTheDocument()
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
