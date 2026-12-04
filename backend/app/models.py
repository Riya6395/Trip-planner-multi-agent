from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class TripRequest(BaseModel):
    """What the traveller wants. Fields stay None until the user has told us."""

    destination: str | None = Field(None, description="City or country to visit")
    origin: str | None = Field("Hyderabad", description="City the trip starts from")
    start_date: date | None = Field(None, description="First day of the trip")
    end_date: date | None = Field(None, description="Last day of the trip")
    travellers: int | None = Field(1, ge=1, le=20, description="Number of people")
    budget_inr: int | None = Field(None, gt=0, description="Total budget for the whole trip, in rupees")
    interests: list[str] = Field(default_factory=list, description="e.g. temples, beaches, food")
    diet: str | None = Field(None, description="e.g. vegetarian, vegan, halal")


REQUIRED = ("destination", "start_date", "end_date", "budget_inr")


class ParseResult(BaseModel):
    request: TripRequest
    missing: list[str]
    question: str | None = Field(None, description="Follow-up to ask when something required is missing")
    reply: str | None = Field(None, description="What the chat says back (answer, follow-up or confirm)")
    # ask: need more details · answer: explored (greeting, weather, question) · confirm: asked "shall I plan?"
    # plan: the traveller said yes, start planning
    action: Literal["ask", "answer", "confirm", "plan"] = "ask"
    topic: str | None = Field(
        None, description="What the last answer was about, e.g. weather, for follow-ups"
    )

    @property
    def complete(self) -> bool:
        return not self.missing


# --- Tool results (what the MCP tools return) ---


class CityInfo(BaseModel):
    city: str
    country: str
    currency: str
    food_per_day_inr: int = Field(description="Typical food cost per person per day")


class FlightOption(BaseModel):
    airline: str
    flight_no: str
    origin: str
    destination: str
    depart: datetime
    arrive: datetime
    stops: int
    price_inr: int = Field(description="Price per person, one way")
    mode: str = Field("flight", description="flight | bus | shared_taxi | cab")
    distance_km: int | None = Field(None, description="Road distance, for road options")
    note: str | None = Field(None, description="e.g. lands at the nearest airport, then a taxi transfer")
    source: str


class HotelOption(BaseModel):
    name: str
    area: str
    rating: float
    price_per_night_inr: int = Field(description="Per room, per night")
    source: str


class DayWeather(BaseModel):
    date: date
    condition: str = Field(description="sunny | cloudy | rain")
    temp_c: int
    rain_chance: float


class Place(BaseModel):
    name: str
    area: str
    category: str
    tags: list[str]
    cost_inr: int = Field(description="Per person")
    hours: float
    outdoor: bool
    matches_interests: bool = False
    lat: float | None = None  # for the map; None when the source has no coordinates
    lon: float | None = None
    source: str


class FlightSearch(BaseModel):
    flights: list[FlightOption]


class HotelSearch(BaseModel):
    hotels: list[HotelOption]


class WeatherReport(BaseModel):
    days: list[DayWeather]


class PlaceSearch(BaseModel):
    places: list[Place]


# --- Plan (what the agents produce) ---


class HotelChoice(BaseModel):
    hotel: HotelOption
    nights: int
    rooms: int
    total_inr: int


class DayPlan(BaseModel):
    date: date
    weather: str
    activities: list[Place]
    cost_inr: int = Field(description="Activity cost for all travellers")
    note: str = ""


class BudgetSummary(BaseModel):
    budget_inr: int
    flights_inr: int
    hotel_inr: int
    activities_inr: int
    food_inr: int
    total_inr: int
    remaining_inr: int = Field(description="Negative when over budget")
    within_budget: bool
    suggestion: str | None = None


class CriticReview(BaseModel):
    passed: bool = Field(description="True when the critic found no problems")
    rounds: int = Field(description="How many times the critic sent work back")
    issues: list[str] = Field(default_factory=list, description="Problems still left in the final plan")
    history: list[str] = Field(default_factory=list, description="What each revision round asked for")
    reason: str | None = Field(
        None, description="One line: the main problem left and why it could not be fixed"
    )


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = Field(0.0, description="From settings.llm_prices; 0 for unpriced (local) models")
    latency_s: float = 0.0


class TripPlan(BaseModel):
    request: TripRequest
    outbound: FlightOption | None = None
    inbound: FlightOption | None = None
    hotel: HotelChoice | None = None
    weather: list[DayWeather] = Field(default_factory=list)
    days: list[DayPlan] = Field(default_factory=list)
    budget: BudgetSummary | None = None
    review: CriticReview | None = None
    usage: Usage | None = None
    warnings: list[str] = Field(default_factory=list)
