import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { APPROVAL } from '../fixtures'
import { Approval } from './Approval'

const approve = () => userEvent.click(screen.getByRole('button', { name: 'Approve and build itinerary' }))

test('lists every flight option per leg with the agent\'s pick selected', () => {
  render(<Approval travellers={2} approval={APPROVAL} onDecide={() => {}} />)
  const outbound = screen.getByRole('group', { name: /Outbound: Hyderabad → Goa · 2027-01-10/ })
  expect(outbound).toHaveTextContent('Akasa Air QP 1327')
  expect(outbound).toHaveTextContent('SpiceJet SG 3011')
  expect(screen.getAllByRole('radio', { name: /QP 1327/ })[0]).toBeChecked()
  expect(screen.getByRole('radio', { name: /SG 3011/ })).not.toBeChecked()
  expect(screen.getByRole('group', { name: /Return/ })).toHaveTextContent('QP 1328')
})

test('flight rows show times, duration, stops and price per person and total', () => {
  render(<Approval travellers={2} approval={APPROVAL} onDecide={() => {}} />)
  const cheap = screen.getByRole('radio', { name: /SG 3011/ }).closest('label')!
  expect(cheap).toHaveTextContent('20:15 → 23:00')
  expect(cheap).toHaveTextContent('2h 45m · 1 stop')
  expect(cheap).toHaveTextContent('₹3,300₹6,600 total')
})

test('approving without changes sends no choices', async () => {
  const onDecide = vi.fn()
  render(<Approval travellers={2} approval={APPROVAL} onDecide={onDecide} />)
  await approve()
  expect(onDecide).toHaveBeenCalledWith({})
})

test('choosing another flight and hotel sends only those', async () => {
  const onDecide = vi.fn()
  render(<Approval travellers={2} approval={APPROVAL} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('radio', { name: /SG 3011/ }))
  await userEvent.click(screen.getByRole('radio', { name: /Colva Beach Retreat/ }))
  await approve()
  expect(onDecide).toHaveBeenCalledWith({ outbound: 'SG 3011@2027-01-10T20:15:00', hotel: 'Colva Beach Retreat' })
})

test('a leg without options says so', () => {
  render(<Approval travellers={1} approval={{ ...APPROVAL, inbound: null, inbound_options: [], hotel: null, hotel_options: [] }} onDecide={() => {}} />)
  expect(screen.getByText('Return: no flight found')).toBeInTheDocument()
  expect(screen.queryByRole('radio', { name: /Colva/ })).not.toBeInTheDocument()
})

test('button is disabled while busy', () => {
  render(<Approval travellers={1} approval={APPROVAL} onDecide={() => {}} busy />)
  expect(screen.getByRole('button', { name: 'Approve and build itinerary' })).toBeDisabled()
})

test('road options can be picked like flights', async () => {
  const bus = { ...APPROVAL.outbound!, airline: 'Uttarakhand Transport', flight_no: 'Ordinary bus', mode: 'bus' as const, distance_km: 84, depart: '2027-01-10T06:00:00', arrive: '2027-01-10T08:54:00', price_inr: 134 }
  const onDecide = vi.fn()
  render(<Approval travellers={2} approval={{ ...APPROVAL, outbound_options: [APPROVAL.outbound!, bus] }} onDecide={onDecide} />)
  const row = screen.getByRole('radio', { name: /Ordinary bus/ }).closest('label')!
  expect(row).toHaveTextContent('🚌 Uttarakhand Transport Ordinary bus')
  expect(row).toHaveTextContent('84 km by road')
  await userEvent.click(screen.getByRole('radio', { name: /Ordinary bus/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Approve and build itinerary' }))
  expect(onDecide).toHaveBeenCalledWith({ outbound: 'Ordinary bus@2027-01-10T06:00:00' })
})
