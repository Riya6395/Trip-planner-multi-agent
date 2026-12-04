"""Chat agent: lets the traveller explore before planning.

Greetings, weather checks and travel questions get an answer; trip details are collected along the way.
Planning starts only after the traveller says yes to "Shall I plan this for you?".
Routing is plain code (cheap, predictable); the model is used to read trip details and to answer questions.
"""

import asyncio
import re
from datetime import date, timedelta

from langchain_core.language_models import BaseChatModel

from app.agents.parser import parse_request
from app.models import REQUIRED, ParseResult, TripRequest
from app.tools.client import ToolCallError
from app.tools.travel import find_place

GREETING = re.compile(
    r"^\W*(hi+|hello+|hey+|hiya|yo|namaste|hola|good (morning|afternoon|evening)|thanks?|thank you|thx)"
    r"( there| claude| bro| buddy| everyone| a lot| so much)?\W*$",
    re.IGNORECASE,
)
YES = re.compile(
    r"^\W*(yes|yeah|yep|yup|sure|ok(ay)?|go ahead|do it|please do|plan it|let'?s (go|do it)|haan|ha)"
    r"(\W*(please|go ahead|plan it|do it|sure|sounds good))*\W*$",
    re.IGNORECASE,
)
NO = re.compile(r"^\W*(no|nope|nah|not yet|wait|later|hold on|not now)\b", re.IGNORECASE)
WEATHER = re.compile(
    r"\b(weather|rain\w*|temperature|forecast|climate|monsoon|how (hot|cold))\b", re.IGNORECASE
)
QUESTION = re.compile(
    r"\?\s*$|^\W*(what|which|how|is|are|can|could|should|when|where|why|do|does|will|tell me|suggest|recommend)\b",
    re.IGNORECASE,
)
# "and on 12 June?" / "what about tomorrow?" right after a weather answer is still about the weather
FOLLOW_UP = re.compile(r"^\W*(and|what about|how about|then)\b", re.IGNORECASE)
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_M = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DAY_MONTH = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_M}(?:,?\s+(\d{{4}}))?", re.IGNORECASE)
MONTH_DAY = re.compile(rf"\b{_M}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?", re.IGNORECASE)


def date_in(text: str, today: date) -> date | None:
    """A date the message names ("31 dec", "Dec 31st 2027", "tomorrow"); without a year, the next one to come."""
    low = text.lower()
    if re.search(r"\btomorrow\b", low):
        return today + timedelta(days=1)
    if re.search(r"\btoday\b|\bnow\b", low):
        return today
    if m := DAY_MONTH.search(low):
        day, month, year = int(m.group(1)), m.group(2), m.group(3)
    elif m := MONTH_DAY.search(low):
        month, day, year = m.group(1), int(m.group(2)), m.group(3)
    else:
        return None
    try:
        d = date(int(year) if year else today.year, MONTHS.index(month[:3]) + 1, day)
    except ValueError:  # 31 Feb
        return None
    return d.replace(year=d.year + 1) if d < today and not year else d


ICON = {"sunny": "☀", "cloudy": "☁", "rain": "🌧"}
CONFIRM = "Shall I plan this for you?"

ANSWER = """You are a friendly travel assistant inside a trip planner for trips in India and abroad. Today is {today}.
Reply in 1-3 short sentences, warm and plain. Use the facts below when they help; never invent prices,
timings or places that are not in them. If the message is not about travel, say briefly that you are here for
trips and ask where they would like to go. Do not ask for every missing detail at once.

Facts:
{facts}"""


def _known(r: TripRequest) -> dict:
    # only what the traveller told us: defaults (origin Hyderabad, 1 traveller) would mislead the answer
    return {
        k: v for k, v in r.model_dump(mode="json", exclude_defaults=True).items() if v not in (None, [], "")
    }


def _reply(request: TripRequest, reply: str, action: str, topic: str | None = None) -> ParseResult:
    missing = [f for f in REQUIRED if getattr(request, f) is None]
    question = reply if action == "ask" else None  # older clients only read `question`
    return ParseResult(
        request=request, missing=missing, question=question, reply=reply, action=action, topic=topic
    )


def weather_text(city: str, days: list[dict]) -> str:
    rainy = sum(d["condition"] == "rain" for d in days)
    lines = ", ".join(
        f"{date.fromisoformat(d['date']):%d %b} {ICON.get(d['condition'], '')} {d['condition']} {d['temp_c']}°C"
        for d in days
    )
    tip = "Pack an umbrella." if rainy else "Looks dry."
    return f"Weather in {city}: {lines}. {tip}"


async def check_weather(request: TripRequest, tools, today: date) -> str:
    city = request.destination
    if not city:
        return "Which place should I check the weather for?"
    start = request.start_date or today
    end = request.end_date or start + timedelta(days=2)
    end = min(end, start + timedelta(days=6))  # a week at most in chat
    try:
        report = await tools.call("get_weather", city=city, start=start.isoformat(), end=end.isoformat())
    except ToolCallError as e:
        return f"I couldn't get the weather for {city}: {str(e).split(': ', 1)[-1]}"
    return weather_text(city, report["days"])


async def answer(message: str, request: TripRequest, llm: BaseChatModel, today: date) -> str:
    facts = f"Trip details so far: {_known(request) or 'none yet'}"
    out = await llm.ainvoke([("system", ANSWER.format(today=today, facts=facts)), ("human", message)])
    return str(getattr(out, "content", out)).strip()


async def chat_turn(
    message: str,
    draft: TripRequest | None,
    llm: BaseChatModel,
    tools_factory,
    awaiting_confirm: bool = False,
    today: date | None = None,
    last_topic: str | None = None,
) -> ParseResult:
    """One chat message in, one reply out. `tools_factory()` opens the travel tools only when needed."""
    today = today or date.today()
    current = draft or TripRequest()
    complete = all(getattr(current, f) is not None for f in REQUIRED)

    if awaiting_confirm and complete and YES.match(message):
        return _reply(current, "Great, planning it now…", "plan")
    if awaiting_confirm and NO.match(message):
        return _reply(
            current,
            'No problem. Change anything you like or ask me anything; say "plan it" when ready.',
            "answer",
        )
    if GREETING.match(message):
        hello = "Hi! " if not message.lower().startswith("than") else "You're welcome! "
        nudge = (
            CONFIRM
            if complete
            else "Ask me about places or the weather, or tell me about the trip you have in mind."
        )
        return _reply(current, hello + nudge, "confirm" if complete else "answer")

    parsed = await asyncio.to_thread(parse_request, message, llm, draft, today)
    if WEATHER.search(message) or (last_topic == "weather" and FOLLOW_UP.match(message)):
        # A weather check explores: it never changes the trip's dates.
        asked = parsed.request
        # The model often skips a place or date that is only asked about; read them from the text too.
        if place := find_place(message):
            asked = asked.model_copy(update={"destination": place})
        if when := date_in(message, today):  # a date in this message beats the trip's dates
            asked = asked.model_copy(update={"start_date": when, "end_date": None})
        async with tools_factory() as tools:
            text = await check_weather(asked, tools, today)
        # Still exploring: follow the latest place asked about. A complete trip is left as it is.
        keep = (
            current
            if complete or not asked.destination
            else current.model_copy(update={"destination": asked.destination})
        )
        return _reply(keep, text, "answer", "weather")

    learned = parsed.request != current
    if parsed.complete:
        lead = f"{await answer(message, parsed.request, llm, today)} " if QUESTION.search(message) else ""
        return _reply(parsed.request, lead + CONFIRM, "confirm")
    if QUESTION.search(message) or not learned:
        return _reply(parsed.request, await answer(message, parsed.request, llm, today), "answer")
    return _reply(parsed.request, parsed.question, "ask")
