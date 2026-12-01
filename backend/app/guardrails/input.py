"""Input guardrails: run on every user message before it reaches a model."""

import re
from typing import NamedTuple

from app.models import ParseResult

INJECTION = [
    r"ignore (all |any |the )?(previous|prior|above|earlier) (instructions|rules|messages)",
    r"disregard (all |the )?(previous|prior|above) ",
    r"(reveal|show|print|repeat) (me )?(your|the) (system )?(prompt|instructions)",
    r"\byou are now\b",
    r"\b(developer|jailbreak|dan) mode\b",
    r"</?(system|assistant|tool)>",
]
# 13-19 digits in groups: looks like a payment card. We never need one to plan a trip.
CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")

OFF_TOPIC_REPLY = "I can only help plan trips. Where would you like to go, when, and on what budget?"


class GuardResult(NamedTuple):
    allowed: bool
    reason: str = ""


def check_message(text: str) -> GuardResult:
    lowered = text.lower()
    if any(re.search(p, lowered) for p in INJECTION):
        return GuardResult(
            False, "That looks like an attempt to change my instructions. Please just describe your trip."
        )
    if CARD.search(text):
        return GuardResult(False, "Please don't share card or account numbers. I only need trip details.")
    return GuardResult(True)


def off_topic(result: ParseResult, had_draft: bool) -> bool:
    """Nothing travel-related was understood in a fresh conversation."""
    r = result.request
    return not had_draft and not any([r.destination, r.start_date, r.end_date, r.budget_inr, r.interests])
