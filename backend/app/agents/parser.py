"""Parser agent: turns a free-text message into a TripRequest and asks for anything missing."""

import re
from datetime import date, timedelta

from langchain_core.language_models import BaseChatModel

from app.models import REQUIRED, ParseResult, TripRequest

SYSTEM = """You extract trip details from a traveller's message. Today is {today}.
Rules:
- Fill a field only if the message states it or clearly implies it. Otherwise leave it null.
- If the message gives both dates ("1 to 5 May"), copy them exactly: start 1 May, end 5 May.
- Turn relative dates ("next Friday", "in April") into exact dates in the future.
  Only when there is a start date plus a duration ("5 days", "a week") use end = start + days - 1.
- budget_inr is the total for the whole trip in Indian rupees: 1 lakh = 100000, so 3 lakh = 300000,
  1.5L = 150000, 50k = 50000.
  Convert other currencies only if the user gives an amount.
- destination: the place they want to visit. Always fill it when a place to visit is named.
- origin: the city they leave from, only if stated ("from Delhi", "Delhi to Goa").
- interests: short lowercase activities, never the destination. diet: one word, or null.
- The message may start with what is already known and what we just asked for. Use that context:
  a bare date in reply to a question about dates is the start date; a duration ("5 days") with a
  known start date gives end = start + days - 1. Only output fields the reply itself gives.

Example (if today is 2026-12-01):
Message: "Pune to Jaipur, 4 days from 5 Feb with my wife, 40k total, we're vegan and love forts"
Output: {{"destination": "Jaipur", "start_date": "2027-02-05", "end_date": "2027-02-08",
"travellers": 2, "budget_inr": 40000, "interests": ["forts"], "diet": "vegan", "origin": "Pune"}}"""

ASK = {
    "destination": "where you'd like to go",
    "dates": "your travel dates (start date and number of days)",
    "start_date": "your start date",
    "end_date": "how many days you'll travel (or your last day)",
    "budget_inr": "your total budget in ₹",
}
DURATION = re.compile(r"\b(\d{1,2})\s*(day|night)s?\b", re.IGNORECASE)
# "from Delhi", "out of Mumbai" (the word "from" before a date is not a city: digits are excluded)
ORIGIN = re.compile(
    r"\b(?:from|out of)\s+([A-Za-z][A-Za-z ]{1,30}?)(?=\s+(?:to|on|in|for)\b|[,.]|$)", re.IGNORECASE
)
# "Bangalore to Dubai ..." at the start of a message
CITY_TO = re.compile(r"^\s*([A-Za-z]+(?: [A-Za-z]+)?)\s+to\s+[A-Za-z]", re.IGNORECASE)
NOT_CITIES = {
    "i",
    "we",
    "want",
    "going",
    "go",
    "trip",
    "travel",
    "plan",
    "me",
    "us",
    "planning",
    "need",
    "like",
}
MONTHS = {
    "jan",
    "feb",
    "mar",
    "apr",
    "may",
    "jun",
    "jul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
    "next",
    "the",
    "today",
    "tomorrow",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}
WEEK = re.compile(r"\b(a|one)\s+week\b", re.IGNORECASE)


def parse_request(
    message: str, llm: BaseChatModel, draft: TripRequest | None = None, today: date | None = None
) -> ParseResult:
    today = today or date.today()
    extracted: TripRequest = llm.with_structured_output(TripRequest, method="json_schema").invoke(
        [("system", SYSTEM.format(today=today.isoformat())), ("human", with_context(message, draft))]
    )
    request = _merge(draft or TripRequest(), extracted)
    request = _apply_origin(request, extracted, message)
    request = _apply_duration(request, message)
    request = _drop_invalid_dates(request, today)
    missing = [f for f in REQUIRED if getattr(request, f) is None]
    return ParseResult(request=request, missing=missing, question=_question(missing))


def with_context(message: str, draft: TripRequest | None) -> str:
    """A follow-up like "10 jun 2027" means nothing alone; tell the model what we know and what we asked."""
    if draft is None:
        return message
    known = {f: v for f, v in draft.model_dump(mode="json").items() if f in REQUIRED and v is not None}
    asked = [f for f in REQUIRED if getattr(draft, f) is None]
    lines = []
    if known:
        lines.append("Already known: " + ", ".join(f"{k}={v}" for k, v in known.items()))
    if asked:
        lines.append("We just asked the traveller for: " + ", ".join(asked))
    return "\n".join([*lines, f"Traveller's reply: {message}"])


def _apply_origin(r: TripRequest, extracted: TripRequest, message: str) -> TripRequest:
    # Code fallback: a small model often leaves origin unset ("From Delhi to Goa" stayed Hyderabad).
    if "origin" in extracted.model_fields_set and extracted.origin:
        return r
    m = ORIGIN.search(message) or CITY_TO.search(message)
    if not m:
        return r
    words = m.group(1).lower().split()
    if words[0] in NOT_CITIES or words[0][:3] in MONTHS or words[0] in MONTHS:
        return r
    city = m.group(1).strip().title()
    if r.destination and city.lower() == r.destination.lower():
        return r
    return r.model_copy(update={"origin": city})


def _apply_duration(r: TripRequest, message: str) -> TripRequest:
    # Code fallback: "5 days" / "4 nights" / "a week" plus a known start date fixes the end date,
    # even when a small model misses it.
    if not r.start_date or r.end_date:
        return r
    if m := DURATION.search(message):
        n = int(m.group(1))
        days = n + 1 if m.group(2).lower() == "night" else n
    elif WEEK.search(message):
        days = 7
    else:
        return r
    return r.model_copy(update={"end_date": r.start_date + timedelta(days=max(days, 1) - 1)})


def _merge(base: TripRequest, new: TripRequest) -> TripRequest:
    # Only fields the new message actually set overwrite the draft, so follow-up answers keep earlier info.
    updates = {k: v for k, v in new.model_dump(exclude_unset=True).items() if v not in (None, [])}
    # A small model sometimes puts an interest in destination ("we like lakes" -> destination "lakes").
    if str(updates.get("destination", "")).lower() in {i.lower() for i in new.interests}:
        del updates["destination"]
    return base.model_copy(update=updates)


def _drop_invalid_dates(r: TripRequest, today: date) -> TripRequest:
    # A small model can return past or reversed dates; clearing them makes the agent ask again.
    if r.start_date and r.start_date < today:
        r = r.model_copy(update={"start_date": None})
    if r.end_date and (r.end_date < today or (r.start_date and r.end_date < r.start_date)):
        r = r.model_copy(update={"end_date": None})
    return r


def _question(missing: list[str]) -> str | None:
    # Deterministic wording: no extra LLM call, and the user always gets one clear question.
    dates = [f for f in missing if f in ("start_date", "end_date")]
    keys = [f for f in missing if f not in dates]
    if len(dates) == 2:
        keys.insert(1 if "destination" in keys else 0, "dates")
    elif dates:
        keys.insert(1 if "destination" in keys else 0, dates[0])
    parts = [ASK[k] for k in keys]
    if not parts:
        return None
    joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return f"Could you tell me {joined}?"
