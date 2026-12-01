"""Side-by-side table of two eval runs: `uv run python -m evals.compare RESULT_A.json RESULT_B.json`."""

import json
import sys
from pathlib import Path

ROWS = [
    ("Scenarios fully passed", lambda s: _pct(s["fully_passed"], s["scenarios"])),
    ("Flights + hotel chosen", lambda s: _pct(*s["checks"].get("complete", (0, 0)))),
    ("Plans within budget (when expected)", lambda s: _pct(*s["checks"].get("budget", (0, 0)))),
    ("Nothing invented reached the user", lambda s: _pct(*s["checks"].get("grounded", (0, 0)))),
    ("No outdoor plans on rainy days", lambda s: _pct(*s["checks"].get("no_rain_outdoor", (0, 0)))),
    ("No empty days", lambda s: _pct(*s["checks"].get("no_empty_days", (0, 0)))),
    ("Dates line up", lambda s: _pct(*s["checks"].get("dates", (0, 0)))),
    ("LLM judge overall (1-5)", lambda s: s.get("judge_overall") or "–"),
    ("Avg latency per request", lambda s: f"{s['avg_latency_s']} s"),
    ("Avg tokens per request", lambda s: f"{s['avg_tokens']:,}"),
]


def _pct(p: int, n: int) -> str:
    return f"{p}/{n} ({p / n:.0%})" if n else "–"


def compare(a: dict, b: dict) -> str:
    name_a, name_b = a["meta"].get("system", a["meta"]["label"]), b["meta"].get("system", b["meta"]["label"])
    lines = [f"| Metric | {name_a} | {name_b} |", "|---|---|---|"]
    lines += [f"| {label} | {f(a['summary'])} | {f(b['summary'])} |" for label, f in ROWS]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    a, b = (json.loads(Path(p).read_text()) for p in sys.argv[1:3])
    print(compare(a, b))
