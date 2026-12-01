import { render, screen } from '@testing-library/react'
import { PLAN } from '../fixtures'
import { PlanView } from './PlanView'

test('shows the trip header, hotel and budget', () => {
  render(<PlanView plan={PLAN} />)
  expect(screen.getByRole('heading', { name: 'Goa: 2027-01-10 → 2027-01-11' })).toBeInTheDocument()
  expect(screen.getByText(/Staying at Panjim Inn Heritage/)).toBeInTheDocument()
  expect(screen.getByText('₹33,760 left')).toBeInTheDocument()
})

test('shows one card per day with weather and indoor/outdoor', () => {
  render(<PlanView plan={PLAN} />)
  expect(screen.getByRole('heading', { name: /Day 1 · 2027-01-10 🌧 rain/ })).toBeInTheDocument()
  expect(screen.getByText(/Goa State Museum/).textContent).toContain('indoor')
  expect(screen.getByText('Indoor day.')).toBeInTheDocument()
})

test('shows the critic review and its history', () => {
  render(<PlanView plan={PLAN} />)
  expect(screen.getByText(/Checked by the critic after 1 revision round/)).toBeInTheDocument()
  expect(screen.getByText('Round 1: sent itinerary agent back: rain')).toBeInTheDocument()
})

test('over-budget plans say by how much', () => {
  const over = { ...PLAN.budget!, within_budget: false, remaining_inr: -5000 }
  render(<PlanView plan={{ ...PLAN, budget: over, review: { ...PLAN.review!, passed: false, issues: ['over budget by ₹5,000'] } }} />)
  expect(screen.getByText('over by ₹5,000')).toBeInTheDocument()
  expect(screen.getByText(/could not fix/)).toBeInTheDocument()
})

test('a rejected trip shows the reason instead of days', () => {
  render(<PlanView plan={{ ...PLAN, days: [], warnings: ["Supervisor: No data for 'Delhi'"] }} />)
  expect(screen.getByRole('heading', { name: "Couldn't plan this trip" })).toBeInTheDocument()
  expect(screen.getByText("Supervisor: No data for 'Delhi'")).toBeInTheDocument()
})

test('shows tokens, time and cost when usage is known', () => {
  render(<PlanView plan={{ ...PLAN, usage: { input_tokens: 1000, output_tokens: 234, cost_usd: 0.0123, latency_s: 9.5 } }} />)
  expect(screen.getByText('1,234 tokens · 9.5s · $0.0123')).toBeInTheDocument()
})
