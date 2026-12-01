import { useState, type FormEvent } from 'react'
import { parseMessage } from '../api'
import { summarise } from '../format'
import type { TripRequest } from '../types'

type Message = { role: 'user' | 'assistant'; text: string }

export function Chat({ onReady, disabled }: { onReady: (r: TripRequest) => void; disabled?: boolean }) {
  const [messages, setMessages] = useState<Message[]>([
    { role: 'assistant', text: 'Where would you like to go? Tell me the place, dates, budget and what you enjoy.' },
  ])
  const [draft, setDraft] = useState<TripRequest | null>(null)
  const [ready, setReady] = useState(false)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)

  async function send(e: FormEvent) {
    e.preventDefault()
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    setMessages((m) => [...m, { role: 'user', text }])
    setBusy(true)
    try {
      const res = await parseMessage(text, draft)
      setDraft(res.request)
      setReady(res.missing.length === 0)
      const reply = res.question ?? `Got it: ${summarise(res.request)}`
      setMessages((m) => [...m, { role: 'assistant', text: reply }])
    } catch (err) {
      setMessages((m) => [...m, { role: 'assistant', text: `Sorry, ${(err as Error).message}` }])
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4">
      <ul className="flex flex-col gap-2" aria-label="Conversation">
        {messages.map((m, i) => (
          <li
            key={i}
            className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${
              m.role === 'user' ? 'self-end bg-indigo-600 text-white' : 'self-start bg-slate-100'
            }`}
          >
            {m.text}
          </li>
        ))}
      </ul>
      <form onSubmit={send} className="flex gap-2">
        <label htmlFor="trip-message" className="sr-only">
          Your message
        </label>
        <input
          id="trip-message"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="e.g. 5 days in Goa from 10 Jan 2027, 2 people, 60k, beaches"
          disabled={busy || disabled}
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:outline-indigo-500"
        />
        <button
          type="submit"
          disabled={busy || disabled || !input.trim()}
          className="rounded-lg bg-slate-800 px-4 py-2 text-sm text-white disabled:opacity-40"
        >
          {busy ? 'Reading…' : 'Send'}
        </button>
      </form>
      {ready && draft && (
        <button
          onClick={() => onReady(draft)}
          disabled={disabled}
          className="self-start rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          Plan my trip
        </button>
      )}
    </section>
  )
}
