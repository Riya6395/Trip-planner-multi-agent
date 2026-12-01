import { useEffect, useRef, useState, type FormEvent } from 'react'

export type ChatMessage = { role: 'user' | 'assistant'; text: string }

/** Left panel: the conversation. App decides what a message means (trip details or a plan edit). */
export function Chat({
  messages,
  onSend,
  busy,
  placeholder,
  action,
  intro,
}: {
  messages: ChatMessage[]
  intro?: { title: string; example: string }
  onSend: (text: string) => void
  busy?: boolean
  placeholder: string
  action?: { label: string; onClick: () => void }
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
          <p className="text-base text-slate-200">{intro.title}</p>
          <p className="mt-2 text-sm text-slate-500">e.g. "{intro.example}"</p>
        </div>
      )}
      <ul
        className={`flex-col gap-2 overflow-y-auto p-4 ${messages.length || busy ? 'flex flex-1' : 'hidden'}`}
        aria-label="Conversation"
      >
        {messages.map((m, i) => (
          <li
            key={i}
            className={`max-w-[85%] whitespace-pre-line rounded-2xl px-3 py-2 text-sm ${
              m.role === 'user' ? 'self-end bg-indigo-600 text-white' : 'self-start bg-slate-800 text-slate-100'
            }`}
          >
            {m.text}
          </li>
        ))}
        {busy && <li className="self-start animate-pulse text-sm text-slate-500">Thinking…</li>}
        <li ref={end} aria-hidden />
      </ul>
      {action && (
        <button
          onClick={action.onClick}
          disabled={busy}
          className="mx-4 mb-2 self-start rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-400 disabled:opacity-40"
        >
          {action.label}
        </button>
      )}
      <form onSubmit={send} className="flex gap-2 border-t border-slate-800 p-3">
        <label htmlFor="trip-message" className="sr-only">
          Your message
        </label>
        <input
          id="trip-message"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={placeholder}
          disabled={busy}
          className="flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500 focus:outline-indigo-400"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="rounded-lg bg-slate-700 px-4 py-2 text-sm text-white hover:bg-slate-600 disabled:opacity-40"
        >
          Send
        </button>
      </form>
    </section>
  )
}
