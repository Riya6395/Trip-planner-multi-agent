"""Run the eval suite: `uv run python -m evals.run [--judge] [--only ID ...] [--label NAME]`.

Writes evals/results/<label>.json (every detail) and evals/results/<label>.md (summary tables).
"""

import argparse
import asyncio
import json
import logging
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import mean

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.language_models import BaseChatModel

from app.agents.parser import parse_request
from app.baseline.single_agent import run_single_agent
from app.config import settings
from app.graph.build import run_plan
from app.llm import get_fast_llm, get_llm
from app.tools.client import open_tools
from app.tools.mcp_server import server
from evals import checks
from evals.judge import judge_plan

HERE = Path(__file__).parent
TODAY = date(2026, 12, 1)  # fixed, so relative dates ("next May") always mean the same thing


def load_scenarios(only: list[str] | None = None) -> list[dict]:
    scenarios = json.loads((HERE / "scenarios.json").read_text())
    return [s for s in scenarios if not only or s["id"] in only]


SYSTEMS = {"multi": run_plan, "single": run_single_agent}


async def run_scenario(
    s: dict,
    llm: BaseChatModel,
    tools,
    judge_llm: BaseChatModel | None = None,
    system: str = "multi",
    fast_llm: BaseChatModel | None = None,
) -> dict:
    expect = s["expect"]
    started = time.perf_counter()
    plan, error = None, None
    with get_usage_metadata_callback() as usage:
        try:
            parsed = await asyncio.to_thread(parse_request, s["message"], fast_llm or llm, None, TODAY)
            if parsed.complete:
                plan = await SYSTEMS[system](parsed.request, tools, llm)
        except Exception as e:  # noqa: BLE001 - a crash is a result to report, not a reason to stop the run
            error = f"{type(e).__name__}: {e}"
    latency = time.perf_counter() - started
    tokens = sum(u["total_tokens"] for u in usage.usage_metadata.values())

    result = {
        "id": s["id"],
        "category": s["category"],
        "latency_s": round(latency, 2),
        "tokens": tokens,
        "error": error,
        "checks": {},
    }
    if error:
        result["checks"]["outcome"] = {"passed": False, "detail": error}
        return result

    outcome = checks.outcome_of(parsed.complete, plan)
    result["outcome"] = outcome
    for name, check in [
        ("outcome", checks.check_outcome(expect, outcome)),
        ("parse", checks.check_parse(expect, parsed.request, parsed.missing)),
    ]:
        result["checks"][name] = {"passed": check[0], "detail": check[1]}
    if outcome == "plan":
        named = {"budget": checks.check_budget(expect, plan)} | {
            n: f(plan) for n, f in checks.PLAN_CHECKS.items()
        }
        for name, check in named.items():
            if check is not None:
                result["checks"][name] = {"passed": check[0], "detail": check[1]}
        result |= {
            "critic_rounds": plan.review.rounds if plan.review else 0,
            "critic_passed": plan.review.passed if plan.review else None,
            "invented_places": checks.invented_places(plan),
            "interest_match": checks.interest_match_rate(plan),
            "total_inr": plan.budget.total_inr if plan.budget else None,
        }
        if judge_llm:
            score = await judge_plan(plan, judge_llm)
            result["judge"] = score.model_dump() if score else None
    return result


def summarise(results: list[dict]) -> dict:
    def rate(name: str, rows=results) -> tuple[int, int]:
        ran = [r["checks"][name]["passed"] for r in rows if name in r["checks"]]
        return sum(ran), len(ran)

    plans = [r for r in results if r.get("outcome") == "plan"]
    revised = [r for r in plans if r.get("critic_rounds")]
    judged = [r["judge"] for r in plans if r.get("judge")]
    names = ["outcome", "parse", "budget", *checks.PLAN_CHECKS]
    per_check = {n: rate(n) for n in names if rate(n)[1]}
    all_passed = sum(all(c["passed"] for c in r["checks"].values()) for r in results)
    matches = [r["interest_match"] for r in plans if r.get("interest_match") is not None]
    by_cat = defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(all(c["passed"] for c in r["checks"].values()))
    return {
        "scenarios": len(results),
        "fully_passed": all_passed,
        "checks": per_check,
        "categories": {c: (sum(v), len(v)) for c, v in by_cat.items()},
        "plans": len(plans),
        "revised_by_critic": len(revised),
        "fixed_by_critic": sum(1 for r in revised if r.get("critic_passed")),
        "invented_places_caught": sum(r.get("invented_places", 0) for r in plans),
        "interest_match": round(mean(matches), 2) if matches else None,
        "judge_overall": round(mean(j["overall"] for j in judged), 2) if judged else None,
        "judge_interest_fit": round(mean(j["interest_fit"] for j in judged), 2) if judged else None,
        "judge_pacing": round(mean(j["pacing"] for j in judged), 2) if judged else None,
        "avg_latency_s": round(mean(r["latency_s"] for r in results), 2),
        "avg_tokens": round(mean(r["tokens"] for r in results)),
        "errors": sum(1 for r in results if r["error"]),
    }


def to_markdown(summary: dict, results: list[dict], meta: dict) -> str:
    def pct(p: int, n: int) -> str:
        return f"{p}/{n} ({p / n:.0%})" if n else "–"

    lines = [
        f"# Eval results — {meta['label']}",
        "",
        (
            f"System `{meta.get('system', 'multi')}` · model `{meta['model']}` · {meta['when']} · "
            f"{summary['scenarios']} scenarios"
        ),
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| **Scenarios fully passed** | **{pct(summary['fully_passed'], summary['scenarios'])}** |",
        *[f"| Check: {name} | {pct(*v)} |" for name, v in summary["checks"].items()],
        f"| Plans revised by critic | {summary['revised_by_critic']} of {summary['plans']} |",
        f"| … of those, passed after revision | {summary['fixed_by_critic']} |",
        f"| Invented places caught by grounding | {summary['invented_places_caught']} (0 reached the user) |",
        f"| Activities matching interests | {summary['interest_match']} |",
    ]
    if summary["judge_overall"] is not None:
        lines += [
            (
                f"| LLM judge (1–5): overall / interests / pacing | {summary['judge_overall']} / "
                f"{summary['judge_interest_fit']} / {summary['judge_pacing']} |"
            )
        ]
    lines += [
        f"| Avg latency per request | {summary['avg_latency_s']} s |",
        f"| Avg tokens per request | {summary['avg_tokens']:,} |",
        f"| Crashes | {summary['errors']} |",
        "",
        "## By category",
        "",
        "| Category | Fully passed |",
        "|---|---|",
        *[f"| {c} | {pct(*v)} |" for c, v in summary["categories"].items()],
        "",
        "## Failures",
        "",
    ]
    failures = [(r["id"], n, c["detail"]) for r in results for n, c in r["checks"].items() if not c["passed"]]
    lines += [f"- `{i}` **{n}**: {d}" for i, n, d in failures] or ["None."]
    return "\n".join(lines) + "\n"


async def main(argv: list[str] | None = None) -> dict:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only", nargs="*", help="scenario ids to run")
    ap.add_argument("--judge", action="store_true", help="also score plans with the LLM judge")
    ap.add_argument(
        "--system", choices=sorted(SYSTEMS), default="multi", help="multi-agent graph or single agent"
    )
    ap.add_argument("--label", default=f"{settings.ollama_model.replace(':', '-')}-{date.today()}")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    args = ap.parse_args(argv)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings.data_source = "mock"  # evals must be repeatable: fixed data, checked against the mock files

    llm = get_llm()
    results = []
    async with open_tools(server) as tools:  # in-process MCP: same protocol, no subprocess per scenario
        for s in load_scenarios(args.only):
            r = await run_scenario(s, llm, tools, llm if args.judge else None, args.system, get_fast_llm())
            status = "PASS" if all(c["passed"] for c in r["checks"].values()) else "FAIL"
            print(f"{status} {r['id']:<24} {r['latency_s']:>6}s  {r.get('outcome', 'error')}", flush=True)
            results.append(r)

    summary = summarise(results)
    meta = {
        "label": args.label,
        "system": args.system,
        "model": settings.ollama_model,
        "when": datetime.now().isoformat(timespec="minutes"),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.label}.json").write_text(
        json.dumps({"meta": meta, "summary": summary, "results": results}, indent=2, default=str)
    )
    (args.out / f"{args.label}.md").write_text(to_markdown(summary, results, meta))
    print(f"\n{summary['fully_passed']}/{summary['scenarios']} fully passed → {args.out / args.label}.md")
    return summary


if __name__ == "__main__":
    asyncio.run(main())
