import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { APPROVAL } from '../fixtures'
import { Approval } from './Approval'

test('shows both flights and the rainy-day note', () => {
  render(<Approval travellers={2} approval={APPROVAL} onDecide={() => {}} />)
  expect(screen.getByText('Akasa Air QP 1327')).toBeInTheDocument()
  expect(screen.getAllByText('non-stop')).toHaveLength(2)
  expect(screen.getByText('Akasa Air QP 1328')).toBeInTheDocument()
  expect(screen.getByText(/1 rainy day/)).toBeInTheDocument()
})

test("preselects the agent's hotel and approving sends no change", async () => {
  const onDecide = vi.fn()
  render(<Approval travellers={2} approval={APPROVAL} onDecide={onDecide} />)
  expect(screen.getByRole('radio', { name: /Panjim Inn Heritage/ })).toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Approve and build itinerary' }))
  expect(onDecide).toHaveBeenCalledWith(null)
})

test('choosing another hotel sends its name', async () => {
  const onDecide = vi.fn()
  render(<Approval travellers={2} approval={APPROVAL} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('radio', { name: /Colva Beach Retreat/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Approve and build itinerary' }))
  expect(onDecide).toHaveBeenCalledWith('Colva Beach Retreat')
})

test('handles a missing flight and no hotel options', () => {
  render(<Approval travellers={2} approval={{ ...APPROVAL, inbound: null, hotel: null, hotel_options: [] }} onDecide={() => {}} />)
  expect(screen.getByText('Return: no flight found')).toBeInTheDocument()
  expect(screen.queryByRole('radio')).not.toBeInTheDocument()
})

test('button is disabled while busy', () => {
  render(<Approval travellers={2} approval={APPROVAL} onDecide={() => {}} busy />)
  expect(screen.getByRole('button', { name: 'Approve and build itinerary' })).toBeDisabled()
})
