# Eval results — v2-qwen3.5-4b

System `multi` · model `qwen3.5:4b` · 2026-12-02T17:19 · 45 scenarios

| Metric | Result |
|---|---|
| **Scenarios fully passed** | **41/45 (91%)** |
| Check: outcome | 39/39 (100%) |
| Check: parse | 38/39 (97%) |
| Check: budget | 10/10 (100%) |
| Check: complete | 31/31 (100%) |
| Check: dates | 31/31 (100%) |
| Check: grounded | 31/31 (100%) |
| Check: no_rain_outdoor | 28/31 (90%) |
| Check: no_empty_days | 31/31 (100%) |
| Check: no_repeats | 31/31 (100%) |
| Check: edit | 6/6 (100%) |
| Plans revised by critic | 10 of 31 |
| … of those, passed after revision | 4 |
| Invented places caught by grounding | 74 (0 reached the user) |
| Activities matching interests | 0.37 |
| LLM judge (1–5): overall / interests / pacing | 2.94 / 4.1 / 3 |
| Avg latency per request | 10.24 s |
| Avg tokens per request | 1,203 |
| Crashes | 0 |

## By category

| Category | Fully passed |
|---|---|
| easy | 8/8 (100%) |
| group | 1/3 (33%) |
| tight_budget | 4/4 (100%) |
| impossible_budget | 2/2 (100%) |
| rain | 2/3 (67%) |
| missing_info | 4/4 (100%) |
| unsupported | 2/2 (100%) |
| day_trip | 1/1 (100%) |
| relative_dates | 2/2 (100%) |
| off_topic | 1/1 (100%) |
| origin | 4/4 (100%) |
| conversation | 4/5 (80%) |
| edit | 6/6 (100%) |

## Failures

- `group-goa-family` **parse**: end_date: expected 2027-12-24, got 2027-12-23
- `group-tokyo-five` **no_rain_outdoor**: outdoor on rainy days: ['2027-10-02 Meiji Jingu Shrine']
- `rain-tokyo-june` **no_rain_outdoor**: outdoor on rainy days: ['2027-06-16 Takeshita Street']
- `chat-date-then-days` **no_rain_outdoor**: outdoor on rainy days: ['2027-06-14 Anjuna Flea Market']
