from datetime import date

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

    @property
    def complete(self) -> bool:
        return not self.missing
