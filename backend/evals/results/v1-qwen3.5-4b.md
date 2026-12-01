# Eval results — baseline-qwen3.5-4b

Model `qwen3.5:4b` · 2026-12-01T12:15 · 30 scenarios

| Metric | Result |
|---|---|
| **Scenarios fully passed** | **23/30 (77%)** |
| Check: outcome | 30/30 (100%) |
| Check: parse | 27/30 (90%) |
| Check: budget | 10/10 (100%) |
| Check: dates | 23/23 (100%) |
| Check: grounded | 23/23 (100%) |
| Check: no_rain_outdoor | 19/23 (83%) |
| Check: no_empty_days | 23/23 (100%) |
| Check: no_repeats | 23/23 (100%) |
| Plans revised by critic | 13 of 23 |
| … of those, passed after revision | 8 |
| Invented places caught by grounding | 77 (0 reached the user) |
| Activities matching interests | 0.39 |
| LLM judge (1–5): overall / interests / pacing | 2.78 / 4.04 / 2.91 |
| Avg latency per request | 13.02 s |
| Avg tokens per request | 1,116 |
| Crashes | 0 |

## By category

| Category | Fully passed |
|---|---|
| easy | 7/8 (88%) |
| group | 1/3 (33%) |
| tight_budget | 4/4 (100%) |
| impossible_budget | 0/2 (0%) |
| rain | 2/3 (67%) |
| missing_info | 4/4 (100%) |
| unsupported | 2/2 (100%) |
| day_trip | 1/1 (100%) |
| relative_dates | 1/2 (50%) |
| off_topic | 1/1 (100%) |

## Failures

- `easy-paris` **parse**: end_date: expected 2027-05-05, got 2027-05-04
- `group-goa-family` **parse**: end_date: expected 2027-12-24, got 2027-12-23
- `group-tokyo-five` **no_rain_outdoor**: outdoor on rainy days: ['2027-10-02 Takeshita Street', '2027-10-02 Meiji Jingu Shrine']
- `impossible-paris` **no_rain_outdoor**: outdoor on rainy days: ['2027-06-04 Luxembourg Gardens']
- `impossible-tokyo` **no_rain_outdoor**: outdoor on rainy days: ['2027-08-02 Meiji Jingu Shrine']
- `rain-tokyo-june` **no_rain_outdoor**: outdoor on rainy days: ['2027-06-16 Takeshita Street']
- `relative-paris` **parse**: end_date: expected 2027-05-04, got 2027-05-03; budget_inr: expected 300000, got 100000
