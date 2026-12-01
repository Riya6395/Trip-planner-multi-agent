import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from './api'
import App from './App'
import { APPROVAL, PLAN, REQUEST } from './fixtures'

afterEach(() => vi.restoreAllMocks())

async function getToApproval() {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockImplementation(async (_r, onEvent) => {
    onEvent({ type: 'step', node: 'supervisor', message: 'Supervisor: planning Goa', warnings: [] })
    onEvent({ type: 'approval', ...APPROVAL })
  })
  render(<App />)
  await userEvent.type(screen.getByLabelText('Your message'), 'Goa')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Plan my trip' }))
}

test('chat → agent steps → approval card', async () => {
  await getToApproval()
  expect(screen.getByText('Supervisor: planning Goa')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Check flights and hotel' })).toBeInTheDocument()
})

test('approving resumes and shows the final plan', async () => {
  await getToApproval()
  const resume = vi.spyOn(api, 'resumeTrip').mockImplementation(async (_t, _h, onEvent) => {
    onEvent({ type: 'plan', plan: PLAN })
  })
  await userEvent.click(screen.getByRole('button', { name: 'Approve and build itinerary' }))
  expect(resume).toHaveBeenCalledWith('t1', null, expect.any(Function))
  expect(await screen.findByRole('heading', { name: /Goa: 2027-01-10/ })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Check flights and hotel' })).not.toBeInTheDocument()
})

test('an error event is shown as an alert', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockImplementation(async (_r, onEvent) => onEvent({ type: 'error', message: 'Planning failed. Try again.' }))
  render(<App />)
  await userEvent.type(screen.getByLabelText('Your message'), 'Goa')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Plan my trip' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Planning failed. Try again.')
})

test('a dropped connection is shown as an alert', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockRejectedValue(new TypeError('network'))
  render(<App />)
  await userEvent.type(screen.getByLabelText('Your message'), 'Goa')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Plan my trip' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Lost connection')
})
