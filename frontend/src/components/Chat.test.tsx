import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import * as api from '../api'
import { REQUEST } from '../fixtures'
import { Chat } from './Chat'

afterEach(() => vi.restoreAllMocks())

const typeAndSend = async (text: string) => {
  await userEvent.type(screen.getByLabelText('Your message'), text)
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
}

test('asks the follow-up question when details are missing', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({
    request: { ...REQUEST, budget_inr: null },
    missing: ['budget_inr'],
    question: 'Could you tell me your total budget in ₹?',
  })
  render(<Chat onReady={() => {}} />)
  await typeAndSend('Goa in January')
  expect(await screen.findByText('Could you tell me your total budget in ₹?')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Plan my trip' })).not.toBeInTheDocument()
})

test('offers to plan once complete, and passes the request on', async () => {
  vi.spyOn(api, 'parseMessage').mockResolvedValue({ request: REQUEST, missing: [], question: null })
  const onReady = vi.fn()
  render(<Chat onReady={onReady} />)
  await typeAndSend('Goa 10-11 Jan 2027, 2 people, 60k, beaches')
  await userEvent.click(await screen.findByRole('button', { name: 'Plan my trip' }))
  expect(onReady).toHaveBeenCalledWith(REQUEST)
})

test('sends the earlier draft with follow-up answers', async () => {
  const spy = vi
    .spyOn(api, 'parseMessage')
    .mockResolvedValueOnce({ request: { ...REQUEST, budget_inr: null }, missing: ['budget_inr'], question: '?' })
    .mockResolvedValueOnce({ request: REQUEST, missing: [], question: null })
  render(<Chat onReady={() => {}} />)
  await typeAndSend('Goa')
  await screen.findByText('?')
  await typeAndSend('60k')
  expect(spy.mock.calls[1]).toEqual(['60k', { ...REQUEST, budget_inr: null }])
})

test('shows an error message when parsing fails', async () => {
  vi.spyOn(api, 'parseMessage').mockRejectedValue(new Error('the model is unavailable'))
  render(<Chat onReady={() => {}} />)
  await typeAndSend('Goa')
  expect(await screen.findByText('Sorry, the model is unavailable')).toBeInTheDocument()
})

test('send is disabled for empty input and while disabled', async () => {
  const { rerender } = render(<Chat onReady={() => {}} />)
  expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  rerender(<Chat onReady={() => {}} disabled />)
  expect(screen.getByLabelText('Your message')).toBeDisabled()
})
