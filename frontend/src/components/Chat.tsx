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
        className={`flex-col gap-5 overflow-y-auto px-5 py-5 ${messages.length || busy ? 'flex flex-1' : 'hidden'}`}
        aria-label="Conversation"
      >
        {messages.map((m, i) => (
          <li
            key={i}
            className={`whitespace-pre-line text-[15px] leading-relaxed ${
              // yours: a grey pill on the right; the assistant's: plain text, like a document
              m.role === 'user' ? 'max-w-[85%] self-end rounded-3xl bg-raised px-4 py-2.5 text-ink' : 'self-start text-ink'
            }`}
          >
            {m.text}
          </li>
        ))}
        {busy && (
          <li className="flex items-center gap-2.5 self-start text-[14px] text-ink-3">
            <span aria-hidden className="h-4 w-4 rounded-full border-2 border-dashed border-ink-3 motion-safe:animate-spin" />
            Thinking…
          </li>
        )}
        <li ref={end} aria-hidden />
      </ul>
      <div className="px-3 pb-2">
        <form onSubmit={send} className="rounded-[24px] border border-line bg-card p-2 pl-4 transition-colors has-[input:focus]:border-marigold has-[input:focus]:ring-2 has-[input:focus]:ring-marigold/25">
          <label htmlFor="trip-message" className="sr-only">
            Your message
          </label>
          <div className="flex items-center gap-2">
            <input
              id="trip-message"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={placeholder}
              disabled={busy}
              className="min-h-11 min-w-0 flex-1 bg-transparent text-[15px] text-ink placeholder:text-ink-3 focus-visible:outline-none"
            />
            <button
              type="submit"
              aria-label="Send"
              disabled={busy || !input.trim()}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-action text-on-action hover:brightness-110 disabled:bg-raised disabled:text-ink-3"
            >
              <svg aria-hidden viewBox="0 0 20 20" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M10 16V4M5 9l5-5 5 5" />
              </svg>
            </button>
          </div>
        </form>
        <p className="mt-1.5 text-center text-[12px] text-ink-3">AI agents can make mistakes. Check details before you book.</p>
      </div>
    </section>
  )
}
