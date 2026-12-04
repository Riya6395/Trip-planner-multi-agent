import { useEffect, useRef, useState, type FormEvent } from 'react'

export type ChatMessage = { role: 'user' | 'assistant'; text: string }

/** Left panel: the conversation. App decides what a message means (trip details or a plan edit). */
export function Chat({
  messages,
  onSend,
  busy,
  placeholder,
  intro,
}: {
  messages: ChatMessage[]
  intro?: { title: string; example: string }
  onSend: (text: string) => void
  busy?: boolean
  placeholder: string
}) {
  const [input, setInput] = useState('')
  const end = useRef<HTMLLIElement>(null)
  useEffect(() => {
    // Braces matter: newer browsers return a Promise from scrollIntoView, and an effect may only return cleanup.
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages.length])

  function send(e: FormEvent) {
    e.preventDefault()
    const text = input.trim()
    if (!text || busy) return
    setInput('')
    onSend(text)
  }

  return (
    <section className="flex h-full min-h-0 flex-col">
      {!messages.length && intro && (
        <div className="m-auto max-w-xs px-4 text-center">
          <p className="text-[17px] leading-snug text-ink">{intro.title}</p>
          <p className="mt-3 text-[14px] text-ink-3">e.g. "{intro.example}"</p>
        </div>
      )}
      <ul
        className={`flex-col gap-2 overflow-y-auto p-4 ${messages.length || busy ? 'flex flex-1' : 'hidden'}`}
        aria-label="Conversation"
      >
        {messages.map((m, i) => (
          <li
            key={i}
            className={`max-w-[85%] whitespace-pre-line rounded-2xl px-3.5 py-2 text-[15px] ${
              m.role === 'user' ? 'self-end bg-you text-white' : 'self-start bg-raised text-ink'
            }`}
          >
            {m.text}
          </li>
        ))}
        {busy && <li className="self-start motion-safe:animate-pulse text-[14px] text-ink-3">Thinking…</li>}
        <li ref={end} aria-hidden />
      </ul>
      <form onSubmit={send} className="flex gap-2 border-t border-line p-3">
        <label htmlFor="trip-message" className="sr-only">
          Your message
        </label>
        <input
          id="trip-message"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={placeholder}
          disabled={busy}
          className="min-h-11 flex-1 rounded-xl border border-line bg-card px-3.5 py-2 text-[15px] text-ink placeholder:text-ink-3"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="min-h-11 rounded-xl bg-marigold px-4 py-2 text-[15px] font-semibold text-on-marigold hover:brightness-110 disabled:bg-raised disabled:text-ink-3"
        >
          Send
        </button>
      </form>
    </section>
  )
}
