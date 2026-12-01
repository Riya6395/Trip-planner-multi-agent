from evals.compare import compare


def run(system, passed, latency):
    return {
        "meta": {"label": system, "system": system},
        "summary": {
            "scenarios": 10,
            "fully_passed": passed,
            "checks": {"complete": (passed, 10)},
            "judge_overall": None,
            "avg_latency_s": latency,
            "avg_tokens": 1500,
        },
    }


def test_has_header_with_both_systems():
    assert compare(run("multi", 8, 10), run("single", 3, 80)).splitlines()[0] == "| Metric | multi | single |"


def test_rows_show_both_results():
    table = compare(run("multi", 8, 10), run("single", 3, 80))
    assert "| Scenarios fully passed | 8/10 (80%) | 3/10 (30%) |" in table
    assert "| Avg latency per request | 10 s | 80 s |" in table


def test_missing_checks_show_a_dash():
    table = compare(run("multi", 8, 10), run("single", 3, 80))
    assert "| No empty days | – | – |" in table and "| LLM judge overall (1-5) | – | – |" in table


def test_falls_back_to_label_without_system():
    a = run("multi", 1, 1)
    a["meta"] = {"label": "v1"}
    assert compare(a, run("single", 1, 1)).startswith("| Metric | v1 | single |")
