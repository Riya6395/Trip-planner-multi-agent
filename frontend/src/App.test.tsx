import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from './api'
import App from './App'
import { APPROVAL, PLAN, REQUEST } from './fixtures'

afterEach(() => vi.restoreAllMocks())

async function say(text: string) {
  await userEvent.type(screen.getByLabelText('Your message'), text)
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
}

async function planned() {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockImplementation(async (_r, onEvent) => {
    onEvent({ type: 'step', node: 'supervisor', message: 'Supervisor: planning Goa', warnings: [] })
    onEvent({ type: 'approval', ...APPROVAL })
  })
  vi.spyOn(api, 'resumeTrip').mockImplementation(async (_t, _h, onEvent) => onEvent({ type: 'plan', plan: PLAN }))
  render(<App />)
  await say('Goa')
  await userEvent.click(await screen.findByRole('button', { name: 'Approve and build itinerary' }))
  await screen.findByRole('heading', { name: 'Hyderabad → Goa' })
}

test('split screen: chat and planner side by side, both start with a centered intro', () => {
  render(<App />)
  expect(screen.getByRole('complementary', { name: 'Chat' })).toHaveTextContent('Where would you like to go?')
  expect(screen.getByRole('complementary', { name: 'Chat' })).toHaveTextContent('e.g. "From Delhi to Goa')
  expect(screen.getByRole('main', { name: 'Planner' })).toHaveTextContent('Your plan will appear here')
})

test('follow-up question shows in chat until details are complete', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({
    request: { ...REQUEST, start_date: null },
    missing: ['start_date'],
    question: 'Could you tell me your start date?',
  })
  render(<App />)
  await say('Goa')
  expect(await screen.findByText('Could you tell me your start date?')).toBeInTheDocument()
})

test('summary shows where you fly from', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockResolvedValue()
  render(<App />)
  await say('Goa')
  expect(await screen.findByText(/Got it: Hyderabad → Goa/)).toBeInTheDocument()
})

test('chat → agents → approval → plan in the planner panel', async () => {
  await planned()
  expect(screen.getByRole('main', { name: 'Planner' })).toHaveTextContent('Supervisor: planning Goa')
  expect(screen.getByText(/Your plan is ready on the right/)).toBeInTheDocument()
})

test('after planning, chat messages edit the plan', async () => {
  await planned()
  const edited = { ...PLAN, days: [PLAN.days[0], { ...PLAN.days[1], activities: [] }] }
  const edit = vi.spyOn(api, 'editPlan').mockResolvedValue({ plan: edited, reply: 'Removed Baga Beach from day 2.' })
  await say('remove baga beach')
  expect(edit).toHaveBeenCalledWith(PLAN, { message: 'remove baga beach' })
  expect(await screen.findByText('Removed Baga Beach from day 2.')).toBeInTheDocument()
  expect(screen.getByText('Nothing planned yet')).toBeInTheDocument()
})

test('day buttons edit the plan without the model', async () => {
  await planned()
  const edit = vi.spyOn(api, 'editPlan').mockResolvedValue({ plan: PLAN, reply: 'Added Sunset cruise to day 1.' })
  await userEvent.type(screen.getByLabelText('Add to day 1'), 'Sunset cruise')
  await userEvent.click(screen.getAllByRole('button', { name: 'Add' })[0])
  expect(edit).toHaveBeenCalledWith(PLAN, { ops: [{ op: 'add', day: 1, name: 'Sunset cruise' }] })
  expect(await screen.findByText('Added Sunset cruise to day 1.')).toBeInTheDocument()
})

test('errors show as an alert in the planner', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockImplementation(async (_r, onEvent) => onEvent({ type: 'error', message: 'Planning failed. Try again.' }))
  render(<App />)
  await say('Goa')
  expect(await screen.findByRole('alert')).toHaveTextContent('Planning failed. Try again.')
})

test('new trip clears the plan and the chat back to the intro', async () => {
  await planned()
  await userEvent.click(screen.getByRole('button', { name: 'New trip' }))
  expect(screen.getByRole('main', { name: 'Planner' })).toHaveTextContent('Your plan will appear here')
  expect(screen.queryByText('Goa')).not.toBeInTheDocument()
  expect(screen.getByText(/Where would you like to go\?/)).toBeInTheDocument()
})

test('planning starts by itself once every detail is known, with no button', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  const start = vi.spyOn(api, 'startTrip').mockResolvedValue()
  render(<App />)
  await say('Goa 10-11 Jan 2027, 2 people, 60k')
  expect(start).toHaveBeenCalledWith(REQUEST, expect.any(Function))
  expect(await screen.findByText(/Got it: Hyderabad → Goa.*Planning now…/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Plan my trip' })).not.toBeInTheDocument()
})

test('planning does not start while details are missing', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({
    request: { ...REQUEST, budget_inr: null },
    missing: ['budget_inr'],
    question: 'Could you tell me your total budget in ₹?',
  })
  const start = vi.spyOn(api, 'startTrip').mockResolvedValue()
  render(<App />)
  await say('Goa in January')
  await screen.findByText('Could you tell me your total budget in ₹?')
  expect(start).not.toHaveBeenCalled()
})

test('the follow-up answer that completes the details starts planning with the full request', async () => {
  vi.spyOn(api, 'parseMessage')
    .mockResolvedValueOnce({ request: { ...REQUEST, budget_inr: null }, missing: ['budget_inr'], question: 'Budget?' })
    .mockResolvedValueOnce({ request: REQUEST, missing: [], question: null })
  const start = vi.spyOn(api, 'startTrip').mockResolvedValue()
  render(<App />)
  await say('Goa')
  await screen.findByText('Budget?')
  expect(start).not.toHaveBeenCalled()
  await say('60k')
  expect(start).toHaveBeenCalledTimes(1)
  expect(start.mock.calls[0][0].budget_inr).toBe(60000)
})

test('Behind the scenes tab shows the live agent trace', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  vi.spyOn(api, 'startTrip').mockImplementation(async (_r, onEvent) => {
    onEvent({ type: 'started', thread_id: 't', phase: 'until approval' })
    onEvent({ type: 'graph', nodes: ['supervisor'], edges: [] })
    onEvent({ type: 'trace', node: 'supervisor', agent: 'supervisor', status: 'ok', start_ms: 0, duration_ms: 9,
      reads: ['request'], writes: { city: 'Goa' }, warnings: [], calls: [] })
    onEvent({ type: 'step', node: 'supervisor', message: 'Supervisor: planning Goa', warnings: [] })
  })
  render(<App />)
  await say('Goa')
  await userEvent.click(await screen.findByRole('tab', { name: 'Behind the scenes' }))
  expect(screen.getByRole('button', { name: 'supervisor: ok' })).toBeInTheDocument()
  expect(screen.queryByText('Supervisor: planning Goa')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Plan' }))
  expect(screen.getByText('Supervisor: planning Goa')).toBeInTheDocument()
})
