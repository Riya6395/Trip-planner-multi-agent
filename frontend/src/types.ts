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

export type ParseResult = { request: TripRequest; missing: string[]; question: string | null }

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

export type TripEvent =
  | { type: 'started'; thread_id: string }
  | StepEvent
  | ({ type: 'approval' } & Approval)
  | { type: 'plan'; plan: TripPlan }
  | { type: 'error'; message: string }

export type EditOp = { op: 'add' | 'remove'; day: number; name: string; cost_inr?: number | null }
export type EditResult = { plan: TripPlan; reply: string }

/** What the traveller changed at approval; omitted fields keep the agents' picks. */
export type Choice = { hotel?: string; outbound?: string; inbound?: string }
