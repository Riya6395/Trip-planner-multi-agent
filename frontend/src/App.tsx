import { useState } from 'react'
import { resumeTrip, startTrip } from './api'
import { Approval } from './components/Approval'
import { Chat } from './components/Chat'
import { PlanView } from './components/PlanView'
import { Timeline } from './components/Timeline'
import type { Approval as ApprovalData, StepEvent, TripEvent, TripPlan, TripRequest } from './types'

export default function App() {
  const [steps, setSteps] = useState<StepEvent[]>([])
  const [running, setRunning] = useState(false)
  const [approval, setApproval] = useState<ApprovalData | null>(null)
  const [plan, setPlan] = useState<TripPlan | null>(null)
  const [error, setError] = useState<string | null>(null)

  function onEvent(e: TripEvent) {
    if (e.type === 'step') setSteps((s) => [...s, e])
    else if (e.type === 'approval') setApproval(e)
    else if (e.type === 'plan') setPlan(e.plan)
    else if (e.type === 'error') setError(e.message)
  }

  async function run(go: () => Promise<void>) {
    setRunning(true)
    setError(null)
    try {
      await go()
    } catch {
      setError('Lost connection to the planner. Try again.')
    } finally {
      setRunning(false)
    }
  }

  const plan_ = (r: TripRequest) => {
    setSteps([])
    setPlan(null)
    setApproval(null)
    return run(() => startTrip(r, onEvent))
  }

  const decide = (hotel: string | null) => {
    const threadId = approval!.thread_id
    setApproval(null)
    return run(() => resumeTrip(threadId, hotel, onEvent))
  }

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-8">
      <header>
        <h1 className="text-2xl font-bold">Trip Planner</h1>
        <p className="text-sm text-slate-500">
          A team of AI agents plans flights, hotel, weather-aware days and budget, and a critic checks the result.
        </p>
      </header>
      <Chat onReady={plan_} disabled={running} />
      <Timeline steps={steps} running={running} />
      {approval && <Approval approval={approval} onDecide={decide} busy={running} />}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      )}
      {plan && <PlanView plan={plan} />}
    </main>
  )
}
