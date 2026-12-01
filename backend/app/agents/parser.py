"""Parser agent: turns a free-text message into a TripRequest and asks for anything missing."""

from datetime import date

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
- interests: short lowercase activities, never the destination. diet: one word, or null.

Example (if today is 2026-12-01):
Message: "4 days in Jaipur from 5 Feb with my wife, 40k total, we're vegan and love forts"
Output: {{"destination": "Jaipur", "start_date": "2027-02-05", "end_date": "2027-02-08",
"travellers": 2, "budget_inr": 40000, "interests": ["forts"], "diet": "vegan"}}"""

ASK = {
    "destination": "where you'd like to go",
    "dates": "your travel dates",
    "budget_inr": "your total budget in ₹",
}


def parse_request(
    message: str, llm: BaseChatModel, draft: TripRequest | None = None, today: date | None = None
) -> ParseResult:
    today = today or date.today()
    extracted: TripRequest = llm.with_structured_output(TripRequest, method="json_schema").invoke(
        [("system", SYSTEM.format(today=today.isoformat())), ("human", message)]
    )
    request = _merge(draft or TripRequest(), extracted)
    request = _drop_invalid_dates(request, today)
    missing = [f for f in REQUIRED if getattr(request, f) is None]
    return ParseResult(request=request, missing=missing, question=_question(missing))


def _merge(base: TripRequest, new: TripRequest) -> TripRequest:
    # Only fields the new message actually set overwrite the draft, so follow-up answers keep earlier info.
    updates = {k: v for k, v in new.model_dump(exclude_unset=True).items() if v not in (None, [])}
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
    asks = {ASK["dates"] if f in ("start_date", "end_date") else ASK[f] for f in missing}
    parts = [a for a in ASK.values() if a in asks]  # keep a stable order
    if not parts:
        return None
    joined = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    return f"Could you tell me {joined}?"
