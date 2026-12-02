import operator
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, TypedDict

from langchain_core.language_models import BaseChatModel

from app.models import (
    BudgetSummary,
    CityInfo,
    CriticReview,
    DayPlan,
    DayWeather,
    FlightOption,
    HotelChoice,
    HotelOption,
    TripRequest,
)


class Tools(Protocol):
    async def call(self, name: str, **args: Any) -> dict: ...


@dataclass
class Deps:
    """Things every agent can use, passed in per run (so tests can swap them)."""

    tools: Tools
    llm: BaseChatModel


class PlanState(TypedDict, total=False):
    """Shared state. Each agent writes only its own keys; warnings from all agents are appended."""

    request: TripRequest
    city: CityInfo
    allocation: dict[str, int]
    outbound: FlightOption | None
    inbound: FlightOption | None
    hotel: HotelChoice | None
    hotel_options: list[HotelOption]
    outbound_options: list[FlightOption]
    inbound_options: list[FlightOption]
    interactive: bool  # pause for the user's approval after flights + hotel are chosen
    weather: list[DayWeather]
    days: list[DayPlan]
    budget: BudgetSummary
    warnings: Annotated[list[str], operator.add]
    # Critic loop
    revision: int  # rounds of fixes so far
    feedback: dict[str, list[str]]  # agent name -> what the critic wants fixed
    cost_cut: Annotated[list[str], operator.add]  # agents already asked to cut cost
    locked: Annotated[list[str], operator.add]  # parts the user chose themselves (e.g. "hotel")
    history: Annotated[list[str], operator.add]  # one line per revision round
    next: str  # where the critic routes: a revise_* node or END
    best: dict  # fewest-issues version seen so far: {"round", "issues", "plan"}
    review: CriticReview
