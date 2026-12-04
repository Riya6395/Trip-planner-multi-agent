import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { GraphShape, TraceRun } from '../types'
import { TraceView } from './TraceView'

const GRAPH: GraphShape = {
  nodes: ['supervisor', 'weather', 'approval', 'critic'],
  edges: [
    { from: 'supervisor', to: 'weather', conditional: true },
    { from: 'weather', to: 'approval', conditional: false },
  ],
}
const RUNS: TraceRun[] = [
  {
    phase: 'until approval',
    running: ['approval'],
    steps: [
      { node: 'supervisor', agent: 'supervisor', status: 'ok', start_ms: 0, duration_ms: 12, reads: ['request'],
        writes: { city: 'Goa' }, warnings: [], calls: [] },
      { node: 'weather', agent: 'weather', status: 'warning', start_ms: 15, duration_ms: 300, reads: ['city'],
        writes: { weather: '5 days' }, warnings: ['used climate averages'],
        calls: [{ kind: 'a2a', name: 'weather-agent', start_ms: 20, ms: 280, ok: false, args: { city: 'Goa' }, result: 'timeout' }] },
    ],
  },
]

test('shows the graph with each agent status, services used, and the run timeline', () => {
  render(<TraceView graph={GRAPH} runs={RUNS} />)
  expect(screen.getByRole('button', { name: 'supervisor: ok' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'weather: warning' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'approval: running' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'critic: not run' })).toBeInTheDocument()
  expect(screen.getByLabelText('Weather agent (A2A) used by weather')).toBeInTheDocument()
  expect(screen.getByText(/Run 1 · until approval · 0.32 s/)).toBeInTheDocument()
  expect(screen.getByText('approval running…')).toBeInTheDocument()
})

test('inspector defaults to the latest step and shows reads, writes, warnings and calls', () => {
  render(<TraceView graph={GRAPH} runs={RUNS} />)
  const inspector = screen.getByRole('heading', { name: 'Inspector' }).parentElement!
  expect(inspector).toHaveTextContent('Read from state:city')
  expect(inspector).toHaveTextContent('Wrote to state:weather 5 days')
  expect(inspector).toHaveTextContent('used climate averages')
  expect(inspector).toHaveTextContent('A2A weather-agent · 280 ms · failed')
  expect(within(inspector).getByText('timeout')).toBeInTheDocument()
})

test('selecting an agent in the graph inspects it; one that has not run says so', async () => {
  render(<TraceView graph={GRAPH} runs={RUNS} />)
  const inspector = screen.getByRole('heading', { name: 'Inspector' }).parentElement!
  await userEvent.click(screen.getByRole('button', { name: 'supervisor: ok' }))
  expect(inspector).toHaveTextContent('Wrote to state:city Goa')
  expect(screen.getByRole('button', { name: 'supervisor: ok' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'critic: not run' }))
  expect(inspector).toHaveTextContent('This agent has not run yet.')
})

test('empty state before any trip, and no graph means nothing to draw', () => {
  const { rerender } = render(<TraceView graph={null} runs={[]} />)
  expect(screen.getByText('Plan a trip to watch the agents work.')).toBeInTheDocument()
  rerender(<TraceView graph={null} runs={RUNS} />)
  expect(screen.queryByRole('group', { name: 'Agent graph' })).not.toBeInTheDocument()
})
