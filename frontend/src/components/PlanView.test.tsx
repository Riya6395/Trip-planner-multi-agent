import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { PLAN } from '../fixtures'
import { PlanView } from './PlanView'

test('header shows where from and where to, with dates and flights', () => {
  render(<PlanView plan={PLAN} />)
  expect(screen.getByRole('heading', { name: 'Hyderabad → Goa' })).toBeInTheDocument()
  expect(screen.getByText('2027-01-10 to 2027-01-11 · 2 travellers')).toBeInTheDocument()
  expect(screen.getByText('✈ Akasa Air QP 1327')).toBeInTheDocument()
  expect(screen.getByText(/Panjim Inn Heritage \(Panaji\) · 1 nights/)).toBeInTheDocument()
})

test('shows budget, critic review and usage', () => {
  render(<PlanView plan={{ ...PLAN, usage: { input_tokens: 1000, output_tokens: 234, cost_usd: 0.0123, latency_s: 9.5 } }} />)
  expect(screen.getByText('₹33,760 left')).toBeInTheDocument()
  expect(screen.getByText(/Checked by the critic after 1 revision round/)).toBeInTheDocument()
  expect(screen.getByText(/1,234 tokens · 9.5s/)).toBeInTheDocument()
})

test('one card per day with weather and indoor/outdoor', () => {
  render(<PlanView plan={PLAN} />)
  expect(screen.getByRole('heading', { name: /Day 1 · 2027-01-10 🌧 rain/ })).toBeInTheDocument()
  expect(screen.getByText(/Goa State Museum/).textContent).toContain('indoor')
})

test('without onEdit there are no edit controls', () => {
  render(<PlanView plan={PLAN} />)
  expect(screen.queryByRole('button', { name: /Remove/ })).not.toBeInTheDocument()
  expect(screen.queryByPlaceholderText('Add your own…')).not.toBeInTheDocument()
})

test('remove button sends a remove op for that day', async () => {
  const onEdit = vi.fn()
  render(<PlanView plan={PLAN} onEdit={onEdit} />)
  await userEvent.click(screen.getByRole('button', { name: 'Remove Baga Beach from day 2' }))
  expect(onEdit).toHaveBeenCalledWith([{ op: 'remove', day: 2, name: 'Baga Beach' }])
})

test('add box sends an add op with the typed name', async () => {
  const onEdit = vi.fn()
  render(<PlanView plan={PLAN} onEdit={onEdit} />)
  await userEvent.type(screen.getByLabelText('Add to day 1'), 'Sunset cruise')
  await userEvent.click(screen.getAllByRole('button', { name: 'Add' })[0])
  expect(onEdit).toHaveBeenCalledWith([{ op: 'add', day: 1, name: 'Sunset cruise' }])
})

test('user-added items are labelled', () => {
  const mine = { ...PLAN.days[0].activities[0], name: 'My cafe', source: 'user:added' }
  render(<PlanView plan={{ ...PLAN, days: [{ ...PLAN.days[0], activities: [mine] }, PLAN.days[1]] }} />)
  expect(screen.getByText(/My cafe/).textContent).toContain('added by you')
})

test('over budget and rejected trips are explained', () => {
  const over = { ...PLAN.budget!, within_budget: false, remaining_inr: -5000 }
  const { unmount } = render(<PlanView plan={{ ...PLAN, budget: over }} />)
  expect(screen.getByText('over by ₹5,000')).toBeInTheDocument()
  unmount()
  render(<PlanView plan={{ ...PLAN, days: [], warnings: ["Supervisor: No data for 'Delhi'"] }} />)
  expect(screen.getByRole('heading', { name: "Couldn't plan this trip" })).toBeInTheDocument()
})

test('each day links to turn-by-turn directions for that day', () => {
  render(<PlanView plan={PLAN} />)
  const links = screen.getAllByRole('link', { name: /Open turn-by-turn directions for day/ })
  expect(links).toHaveLength(2)
  const day2 = new URL(links[1].getAttribute('href')!)
  expect(day2.searchParams.get('waypoints')).toBe('Baga Beach, Goa')
  expect(links[1]).toHaveAttribute('target', '_blank')
  expect(links[1]).toHaveTextContent('Open turn-by-turn in Google Maps ↗')
})

test('no directions link on an empty day and no route button anywhere', () => {
  render(<PlanView plan={{ ...PLAN, days: [{ ...PLAN.days[0], activities: [] }, PLAN.days[1]] }} />)
  expect(screen.getAllByRole('link', { name: /Open turn-by-turn/ })).toHaveLength(1)
  expect(screen.queryByRole('button', { name: /route/i })).not.toBeInTheDocument()
})

test('critic history and open issues are not listed, only the verdict', () => {
  const review = { passed: false, rounds: 1, history: ['You chose Panjim Inn Heritage', 'Round 1: sent flight agent back'], issues: ['over budget by ₹2,500'] }
  render(<PlanView plan={{ ...PLAN, review }} />)
  expect(screen.getByText(/Critic found problems it could not fix after 1 revision round/)).toBeInTheDocument()
  expect(screen.queryByText('You chose Panjim Inn Heritage')).not.toBeInTheDocument()
  expect(screen.queryByText(/sent flight agent back/)).not.toBeInTheDocument()
  expect(screen.queryByText('over budget by ₹2,500')).not.toBeInTheDocument()
})

test('a failed review shows its one-line reason', () => {
  const reason = 'Over budget by ₹2,500: flights were already cut to the cheapest and you chose the hotel.'
  render(<PlanView plan={{ ...PLAN, review: { passed: false, rounds: 1, history: [], issues: ['x'], reason } }} />)
  expect(screen.getByText(reason)).toBeInTheDocument()
})

test('a passed review shows no reason line', () => {
  render(<PlanView plan={{ ...PLAN, review: { passed: true, rounds: 0, history: [], issues: [], reason: 'stale' } }} />)
  expect(screen.queryByText('stale')).not.toBeInTheDocument()
})

describe('Download PDF button', () => {
  test('downloads the current plan', async () => {
    const download = vi.spyOn(await import('../api'), 'downloadPlanPdf').mockResolvedValue()
    render(<PlanView plan={PLAN} />)
    await userEvent.click(screen.getByRole('button', { name: '⬇ Download PDF' }))
    expect(download).toHaveBeenCalledWith(PLAN)
    vi.restoreAllMocks()
  })

  test('shows progress while preparing', async () => {
    let finish = () => {}
    vi.spyOn(await import('../api'), 'downloadPlanPdf').mockReturnValue(new Promise<void>((r) => (finish = r)))
    render(<PlanView plan={PLAN} />)
    await userEvent.click(screen.getByRole('button', { name: '⬇ Download PDF' }))
    expect(screen.getByRole('button', { name: 'Preparing…' })).toBeDisabled()
    finish()
    expect(await screen.findByRole('button', { name: '⬇ Download PDF' })).toBeEnabled()
    vi.restoreAllMocks()
  })

  test('shows the error if the download fails', async () => {
    vi.spyOn(await import('../api'), 'downloadPlanPdf').mockRejectedValue(new Error('Download failed (500)'))
    render(<PlanView plan={PLAN} />)
    await userEvent.click(screen.getByRole('button', { name: '⬇ Download PDF' }))
    expect(await screen.findByText('Download failed (500)')).toBeInTheDocument()
    vi.restoreAllMocks()
  })

  test('no download button when the trip could not be planned', () => {
    render(<PlanView plan={{ ...PLAN, days: [], warnings: ['Supervisor: No data'] }} />)
    expect(screen.queryByRole('button', { name: /Download PDF/ })).not.toBeInTheDocument()
  })
})
