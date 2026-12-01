import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Chat } from './Chat'

const MSGS = [
  { role: 'assistant' as const, text: 'Where to?' },
  { role: 'user' as const, text: 'Goa' },
]

test('shows the conversation with user and assistant styles', () => {
  render(<Chat messages={MSGS} onSend={() => {}} placeholder="Describe your trip…" />)
  expect(screen.getByText('Where to?')).toHaveClass('bg-slate-800')
  expect(screen.getByText('Goa')).toHaveClass('bg-indigo-600')
})

test('sends trimmed text and clears the box', async () => {
  const onSend = vi.fn()
  render(<Chat messages={MSGS} onSend={onSend} placeholder="Describe your trip…" />)
  const box = screen.getByLabelText('Your message')
  await userEvent.type(box, '  Goa in June  ')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  expect(onSend).toHaveBeenCalledWith('Goa in June')
  expect(box).toHaveValue('')
})

test('send is disabled for empty input and while busy', () => {
  const { rerender } = render(<Chat messages={MSGS} onSend={() => {}} placeholder="x" />)
  expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  rerender(<Chat messages={MSGS} onSend={() => {}} placeholder="x" busy />)
  expect(screen.getByLabelText('Your message')).toBeDisabled()
  expect(screen.getByText('Thinking…')).toBeInTheDocument()
})

test('shows the action button when given and runs it', async () => {
  const onClick = vi.fn()
  render(<Chat messages={MSGS} onSend={() => {}} placeholder="x" action={{ label: 'Plan my trip', onClick }} />)
  await userEvent.click(screen.getByRole('button', { name: 'Plan my trip' }))
  expect(onClick).toHaveBeenCalled()
})

test('placeholder tells the user what to type', () => {
  render(<Chat messages={MSGS} onSend={() => {}} placeholder='Change the plan, e.g. "add Baga Beach on day 2"' />)
  expect(screen.getByPlaceholderText(/add Baga Beach on day 2/)).toBeInTheDocument()
})

test('empty chat shows the centered intro instead of a bubble', () => {
  const intro = { title: 'Where would you like to go?', example: 'From Delhi to Goa, 60k' }
  const { rerender } = render(<Chat messages={[]} onSend={() => {}} placeholder="x" intro={intro} />)
  expect(screen.getByText('Where would you like to go?')).not.toHaveClass('bg-slate-800')
  expect(screen.getByText('e.g. "From Delhi to Goa, 60k"')).toBeInTheDocument()
  rerender(<Chat messages={MSGS} onSend={() => {}} placeholder="x" intro={intro} />)
  expect(screen.queryByText('Where would you like to go?')).not.toBeInTheDocument()
})
