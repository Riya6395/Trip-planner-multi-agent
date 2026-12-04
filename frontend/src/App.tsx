import { useState } from 'react'
import { editPlan, parseMessage, resumeTrip, startTrip } from './api'
import { Approval } from './components/Approval'
import { Chat, type ChatMessage } from './components/Chat'
import { PlanView } from './components/PlanView'
import { Timeline } from './components/Timeline'
import { TraceView } from './components/TraceView'
import { summarise } from './format'
import { applyTraceEvent } from './trace'
import { ThemeSwitch } from './components/ThemeSwitch'
import type { Approval as ApprovalData, Choice, EditOp, GraphShape, StepEvent, TraceRun, TripEvent, TripPlan, TripRequest } from './types'

const INTRO = {
  title: 'Hi! Where would you like to go? Ask me about places or the weather, or tell me your trip.',
  example: 'From Delhi to Goa, 10 Jun 2027 for 5 days, 2 people, 60k, beaches',
}

export default function App() {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState<TripRequest | null>(null)
  const [awaitingConfirm, setAwaitingConfirm] = useState(false) // we asked "Shall I plan this for you?"
  const [topic, setTopic] = useState<string | null>(null) // e.g. weather, so "and on 12 June?" follows on
  const [steps, setSteps] = useState<StepEvent[]>([])
  const [running, setRunning] = useState(false)
  const [approval, setApproval] = useState<ApprovalData | null>(null)
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<'plan' | 'trace'>('plan')
  const [traceGraph, setTraceGraph] = useState<GraphShape | null>(null)
  const [traceRuns, setTraceRuns] = useState<TraceRun[]>([])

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
    setTraceRuns((r) => applyTraceEvent(r, e))
    if (e.type === 'graph') setTraceGraph({ nodes: e.nodes, edges: e.edges })
    else if (e.type === 'step') setSteps((s) => [...s, e])
    else if (e.type === 'approval') {
      setApproval(e)
      say('Travel and hotel options are ready on the right. Pick the ones you want (or keep the agents\' picks) and approve.')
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
      const res = await parseMessage(text, draft, awaitingConfirm, topic)
      setDraft(res.request)
      setAwaitingConfirm(res.action === 'confirm')
      setTopic(res.topic ?? null)
      // Explore freely; plan only after the traveller says yes to "Shall I plan this for you?"
      if (res.action !== 'plan') {
        const reply = res.reply ?? res.question ?? ''
        say(res.action === 'confirm' ? `Got it: ${summarise(res.request)} ${reply}` : reply)
        return
      }
      say(res.reply ?? 'Planning now…')
      setSteps([])
      setPlan(null)
      setApproval(null)
      setTraceRuns([])
      await startTrip(res.request, onEvent)
    }).catch(() => {})
  }

  function decide(choice: Choice) {
    const threadId = approval!.thread_id
    setApproval(null)
    return busy(() => resumeTrip(threadId, choice, onEvent))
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
    setAwaitingConfirm(false)
    setTopic(null)
    setPlan(null)
    setApproval(null)
    setSteps([])
    setTraceRuns([])
    setTraceGraph(null)
    setMessages([]) // back to the centered intro
  }

  const hasPlan = Boolean(plan?.days.length)
  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <div>
          <h1 className="flex items-center gap-2 text-[17px] font-semibold">
            <img src="/favicon.svg" alt="" className="h-7 w-7" />
            Trip Planner
          </h1>
          <p className="mt-0.5 text-[13px] text-ink-3">AI agents plan flights, hotel, weather-aware days and budget; a critic checks it.</p>
        </div>
        <div className="flex items-center gap-2">
          <ThemeSwitch />
          {(plan || draft) && (
            <button onClick={startOver} disabled={running} className="min-h-9 rounded-lg border border-line px-3 text-[13px] font-medium text-ink-2 hover:bg-raised hover:text-ink disabled:opacity-40">
              New trip
            </button>
          )}
        </div>
      </header>
      <div className="grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)_minmax(0,1fr)] md:grid-cols-[minmax(320px,380px)_1fr] md:grid-rows-1">
        <aside className="min-h-0 border-b border-line md:border-r md:border-b-0" aria-label="Chat">
          <Chat
            messages={messages}
            intro={INTRO}
            onSend={send}
            busy={running}
            placeholder={hasPlan ? 'Change the plan, e.g. "add Baga Beach on day 2"' : 'Describe your trip…'}
          />
        </aside>
        <main className={`mx-auto flex min-h-0 w-full max-w-5xl flex-col gap-4 p-4 md:p-6 ${tab === 'trace' ? 'overflow-hidden' : 'overflow-y-auto'}`} aria-label="Planner">
          {(steps.length > 0 || traceRuns.length > 0) && (
            <div role="tablist" aria-label="Planner view" className="flex gap-1 self-start rounded-lg border border-line bg-card p-1">
              {(
                [
                  ['plan', 'Plan'],
                  ['trace', 'Behind the scenes'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  role="tab"
                  aria-selected={tab === id}
                  onClick={() => setTab(id)}
                  className={`min-h-9 rounded-md px-3 text-[13px] font-medium ${tab === id ? 'bg-raised text-ink' : 'text-ink-3 hover:text-ink'}`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          {tab === 'trace' ? (
            <TraceView graph={traceGraph} runs={traceRuns} />
          ) : (
            <>
              {!steps.length && !plan && !running && (
                <div className="m-auto max-w-sm text-center text-[14px] text-ink-3">
                  <p className="text-[17px] text-ink-2">Your plan will appear here</p>
                  <p className="mt-1">Flights, hotel, budget, a map and a day-by-day itinerary you can edit.</p>
                </div>
              )}
              <Timeline steps={steps} running={running && !plan} />
              {approval && (
                <Approval approval={approval} travellers={draft?.travellers ?? 1} onDecide={decide} busy={running} />
              )}
              {error && (
                <p role="alert" className="rounded-xl border border-bad/40 bg-bad/10 p-3 text-[14px] text-bad">
                  {error}
                </p>
              )}
              {plan && <PlanView plan={plan} onEdit={edit} busy={running} />}
            </>
          )}
        </main>
      </div>
    </div>
  )
}
