import { useState } from 'react'
import { editPlan, parseMessage, resumeTrip, startTrip } from './api'
import { Approval } from './components/Approval'
import { Chat, type ChatMessage } from './components/Chat'
import { PlanView } from './components/PlanView'
import { Timeline } from './components/Timeline'
import { summarise } from './format'
import type { Approval as ApprovalData, EditOp, StepEvent, TripEvent, TripPlan, TripRequest } from './types'

const INTRO = {
  title: 'Where would you like to go? Tell me where from, the place, dates, budget and what you enjoy.',
  example: 'From Delhi to Goa, 10 Jun 2027 for 5 days, 2 people, 60k, beaches',
}

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState<TripRequest | null>(null)
  const [ready, setReady] = useState(false)
  const [steps, setSteps] = useState<StepEvent[]>([])
  const [running, setRunning] = useState(false)
  const [approval, setApproval] = useState<ApprovalData | null>(null)
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [error, setError] = useState<string | null>(null)

  const say = (text: string) => setMessages((m) => [...m, { role: 'assistant', text }])

  async function busy(go: () => Promise<void>) {
    setRunning(true)
    setError(null)
    try {
      await go()
    } catch (e) {
      setError(e instanceof TypeError ? 'Lost connection to the planner. Try again.' : (e as Error).message)
    } finally {
      setRunning(false)
    }
  }

  function onEvent(e: TripEvent) {
    if (e.type === 'step') setSteps((s) => [...s, e])
    else if (e.type === 'approval') {
      setApproval(e)
      say('Flights and hotel are ready on the right. Approve them (or pick another hotel) to build the days.')
    } else if (e.type === 'plan') {
      setPlan(e.plan)
      if (e.plan.days.length)
        say('Your plan is ready on the right. Ask me to change it, e.g. "add Baga Beach on day 2", or use + Add on any day.')
    } else if (e.type === 'error') setError(e.message)
  }

  // A message means trip details before a plan exists, and a change to the plan after.
  function send(text: string) {
    setMessages((m) => [...m, { role: 'user', text }])
    return busy(async () => {
      if (plan?.days.length) {
        const res = await editPlan(plan, { message: text })
        setPlan(res.plan)
        say(res.reply)
        return
      }
      const res = await parseMessage(text, draft)
      setDraft(res.request)
      setReady(res.missing.length === 0)
      say(res.question ?? `Got it: ${summarise(res.request)}\nSay "from <city>" to change where you fly from.`)
    }).catch(() => {})
  }

  function planTrip() {
    if (!draft) return
    setSteps([])
    setPlan(null)
    setApproval(null)
    setReady(false)
    return busy(() => startTrip(draft, onEvent))
  }

  function decide(hotel: string | null) {
    const threadId = approval!.thread_id
    setApproval(null)
    return busy(() => resumeTrip(threadId, hotel, onEvent))
  }

  function edit(ops: EditOp[]) {
    if (!plan) return
    return busy(async () => {
      const res = await editPlan(plan, { ops })
      setPlan(res.plan)
      say(res.reply)
    })
  }

  function startOver() {
    setDraft(null)
    setPlan(null)
    setApproval(null)
    setSteps([])
    setReady(false)
    setMessages([]) // back to the centered intro
  }

  const hasPlan = Boolean(plan?.days.length)
  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-slate-800 px-4 py-3">
        <div>
          <h1 className="text-lg font-bold">Trip Planner</h1>
          <p className="text-xs text-slate-500">AI agents plan flights, hotel, weather-aware days and budget; a critic checks it.</p>
        </div>
        {(plan || draft) && (
          <button onClick={startOver} disabled={running} className="text-xs text-slate-400 hover:text-white disabled:opacity-40">
            New trip
          </button>
        )}
      </header>
      <div className="grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)_minmax(0,1fr)] md:grid-cols-[minmax(320px,2fr)_3fr] md:grid-rows-1">
        <aside className="min-h-0 border-b border-slate-800 md:border-r md:border-b-0" aria-label="Chat">
          <Chat
            messages={messages}
            intro={INTRO}
            onSend={send}
            busy={running}
            placeholder={hasPlan ? 'Change the plan, e.g. "add Baga Beach on day 2"' : 'Describe your trip…'}
            action={ready && !hasPlan && !approval ? { label: 'Plan my trip', onClick: planTrip } : undefined}
          />
        </aside>
        <main className="flex min-h-0 flex-col gap-4 overflow-y-auto p-4" aria-label="Planner">
          {!steps.length && !plan && !running && (
            <div className="m-auto max-w-sm text-center text-sm text-slate-500">
              <p className="text-base text-slate-300">Your plan will appear here</p>
              <p className="mt-1">Flights, hotel, budget, a map and a day-by-day itinerary you can edit.</p>
            </div>
          )}
          <Timeline steps={steps} running={running && !plan} />
          {approval && (
            <Approval approval={approval} travellers={draft?.travellers ?? 1} onDecide={decide} busy={running} />
          )}
          {error && (
            <p role="alert" className="rounded-lg border border-red-500/40 bg-red-950/50 p-3 text-sm text-red-300">
              {error}
            </p>
          )}
          {plan && <PlanView plan={plan} onEdit={edit} busy={running} />}
        </main>
      </div>
    </div>
  )
}
