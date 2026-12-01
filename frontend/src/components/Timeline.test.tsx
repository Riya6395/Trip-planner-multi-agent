import { render, screen } from '@testing-library/react'
import { Timeline } from './Timeline'

const step = (node: string, message: string, warnings: string[] = []) => ({ type: 'step' as const, node, message, warnings })

test('renders nothing before planning starts', () => {
  const { container } = render(<Timeline steps={[]} running={false} />)
  expect(container).toBeEmptyDOMElement()
})

test('lists each agent step in order', () => {
  render(<Timeline steps={[step('supervisor', 'Supervisor: planning Goa'), step('flight', 'Flight agent: QP 1327')]} running={false} />)
  const items = screen.getAllByRole('listitem')
  expect(items.map((i) => i.textContent)).toEqual(['Supervisor: planning Goa', 'Flight agent: QP 1327'])
})

test('shows warnings under their step', () => {
  render(<Timeline steps={[step('hotel', 'Hotel agent: x', ['Hotel agent: over budget'])]} running={false} />)
  expect(screen.getByText('Hotel agent: over budget')).toHaveClass('text-amber-700')
})

test('shows a working indicator while running', () => {
  render(<Timeline steps={[]} running />)
  expect(screen.getByText('Working…')).toBeInTheDocument()
})

test('announces updates politely to screen readers', () => {
  render(<Timeline steps={[step('critic', 'Critic: plan passed')]} running={false} />)
  expect(screen.getByRole('list')).toHaveAttribute('aria-live', 'polite')
})
