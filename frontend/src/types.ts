// Mirrors backend/app/models.py (JSON shapes).

export type TripRequest = {
  destination: string | null
  origin: string | null
  start_date: string | null
  end_date: string | null
  travellers: number | null
  budget_inr: number | null
  interests: string[]
  diet: string | null
}

export type ParseResult = {
  request: TripRequest
  missing: string[]
  question: string | null
  reply?: string | null
  /** ask: need details · answer: small talk, weather, a question · confirm: "Shall I plan?" · plan: they said yes */
  action?: 'ask' | 'answer' | 'confirm' | 'plan'
  topic?: string | null
}

export type Flight = {
  airline: string
  flight_no: string
  origin: string
  destination: string
  depart: string
  arrive: string
  stops: number
  price_inr: number
  mode?: 'flight' | 'bus' | 'shared_taxi' | 'cab'
  distance_km?: number | null
  note?: string | null
}

export type Hotel = { name: string; area: string; rating: number; price_per_night_inr: number }
export type HotelChoice = { hotel: Hotel; nights: number; rooms: number; total_inr: number }
export type DayWeather = { date: string; condition: string; temp_c: number; rain_chance: number }

export type Place = {
  name: string
  area: string
  category: string
  cost_inr: number
  outdoor: boolean
  matches_interests: boolean
  lat?: number | null
  lon?: number | null
  source?: string
}

export type DayPlan = { date: string; weather: string; activities: Place[]; cost_inr: number; note: string }

export type Budget = {
  budget_inr: number
  flights_inr: number
  hotel_inr: number
  activities_inr: number
  food_inr: number
  total_inr: number
  remaining_inr: number
  within_budget: boolean
  suggestion: string | null
}

export type Review = { passed: boolean; rounds: number; issues: string[]; history: string[]; reason?: string | null }

export type Usage = { input_tokens: number; output_tokens: number; cost_usd: number; latency_s: number }

export type TripPlan = {
  request: TripRequest
  outbound: Flight | null
  inbound: Flight | null
  hotel: HotelChoice | null
  weather: DayWeather[]
  days: DayPlan[]
  budget: Budget | null
  review: Review | null
  usage?: Usage | null
  warnings: string[]
}

export type Approval = {
  thread_id: string
  outbound: Flight | null
  inbound: Flight | null
  outbound_options?: Flight[]
  inbound_options?: Flight[]
  hotel: HotelChoice | null
  hotel_options: Hotel[]
  weather: DayWeather[]
}

export type StepEvent = { type: 'step'; node: string; message: string; warnings: string[] }

// Behind the scenes: what each agent did, from the backend trace
export type TraceCall = {
  kind: 'mcp' | 'a2a' | 'llm'
  name: string
  start_ms: number
  ms: number
  ok: boolean
  args?: Record<string, unknown>
  result?: string
  prompt?: string
  output?: string
  tokens?: number | null
}
export type TraceStep = {
  node: string
  agent: string
  status: 'ok' | 'warning' | 'failed' | 'waiting'
  start_ms: number
  duration_ms: number
  reads: string[]
  writes: Record<string, string>
  warnings: string[]
  calls: TraceCall[]
}
export type GraphShape = { nodes: string[]; edges: { from: string; to: string; conditional: boolean }[] }
/** One streamed run: until the approval pause, or after it. */
export type TraceRun = { phase: string; steps: TraceStep[]; running: string[] }

export type TripEvent =
  | { type: 'started'; thread_id: string; phase?: string }
  | ({ type: 'graph' } & GraphShape)
  | { type: 'node_start'; node: string; t_ms: number }
  | ({ type: 'trace' } & TraceStep)
  | StepEvent
  | ({ type: 'approval' } & Approval)
  | { type: 'plan'; plan: TripPlan }
  | { type: 'error'; message: string }

export type EditOp = { op: 'add' | 'remove'; day: number; name: string; cost_inr?: number | null }
export type EditResult = { plan: TripPlan; reply: string }

/** What the traveller changed at approval; omitted fields keep the agents' picks. */
export type Choice = { hotel?: string; outbound?: string; inbound?: string }
