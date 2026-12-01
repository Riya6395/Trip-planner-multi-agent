import operator
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, TypedDict

from langchain_core.language_models import BaseChatModel

from app.models import BudgetSummary, CityInfo, DayPlan, DayWeather, FlightOption, HotelChoice, TripRequest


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
    weather: list[DayWeather]
    days: list[DayPlan]
    budget: BudgetSummary
    warnings: Annotated[list[str], operator.add]
