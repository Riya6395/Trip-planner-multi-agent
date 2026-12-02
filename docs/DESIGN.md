# Design notes

Key decisions, the trade-offs behind them, and what the evals changed.

## 1. Multi-agent graph, not one agent with tools

A **supervisor graph** (LangGraph) splits the job into specialists — transport, hotel, weather, itinerary, budget,
critic — with typed shared state. Transport, hotel and weather run **in parallel**.

The single-agent baseline (`backend/app/baseline/single_agent.py`) gets the same MCP tools and the same output
format. With a 4B local model it took 80–110 s per trip, often chose no flights or hotel (it called the flight tool
with airport codes and never retried), and repeated places. The graph takes ~10 s and always fills every part.
Run both with `evals.run --system multi|single` and compare with `evals.compare`.

## 2. The LLM only where judgement is needed

Parsing the user's message, arranging places into days, and reading chat edits use the model. Choosing the
cheapest/best option, budgeting, rain fixes, cost cuts and the critic's checks are **plain code**: faster, free,
testable, and they do not drift. The model suggests; code guarantees.

## 3. Grounding: nothing un-sourced reaches the user

The itinerary model may only use place names returned by the tools. Code drops anything else (74 invented places
were caught in the v2 eval; 0 reached the user), and an output guardrail checks every place, hotel and transport
option has a tool source. Things the traveller adds themselves are marked `user:` instead.

## 4. A critic that fixes, not just flags

The critic finds the top problem and sends it to **the one agent that owns it**, with written feedback and, for cost
problems, that agent's budget cut by exactly the overspend. Rules that came from real runs:

- **Max 2 rounds**, then stop honestly with a one-line reason ("Over budget by ₹1,400: flights were already cut to
  the cheapest, you chose the hotel…").
- **Never accept a worse plan**: a small model sometimes made a plan worse on revision, so the critic keeps the
  version with the fewest problems.
- **What the user chose is locked**: a hotel or flight picked at approval is never swapped to save money.

## 5. Human in the loop with saved state

The graph pauses after transport and hotel (LangGraph `interrupt`), with state in a Postgres checkpointer, so approval
can come minutes later from another request. Checkpoints only deserialize an explicit allow-list of the app's models.

## 6. MCP for tools, A2A for a remote agent

All travel data goes through one **MCP server**, so mock data can be swapped for live APIs (`DATA_SOURCE=real`:
OpenWeather/Open-Meteo weather, Wikipedia places) without touching agents. Clear tool descriptions matter: the single
agent failed until `search_flights` said "city names, not airport codes". The weather agent also runs as an **A2A**
service with an agent card, to show agents as separate services.

## 7. Road travel for short trips

Kashipur → Bhimtal is 84 km; nobody flies it. Transport options come from the distance: under 250 km road only
(bus, shared taxi, cab), 250–600 km road and flights, longer trips flights (into the nearest airport for hill towns,
with the taxi transfer noted). Only the final climb counts as mountain road, which keeps times close to real ones.

## 8. Failure handling and visibility

Tool calls retry once on transport errors (never on "bad input" errors); models have timeouts; a failed agent becomes
a warning and the rest of the plan still comes back. Every agent step is logged as `✓ ok`, `⚠ warning` or
`✗ FAILED` with the reason, which is how a stale weather-agent container was found in seconds.

## 9. Evals drive the changes

Unit tests (431 backend, 81 frontend) use fake models and check the code. The eval suite runs the real model on 45
scenarios — single messages, multi-turn conversations, departure cities, impossible budgets, rain, chat edits — with
rule checks and an LLM judge. Changes it drove:

| Eval finding | Fix |
|---|---|
| "1 to 5 May" ended on the 4th; "3 lakh" read as 1 lakh | parser rules for explicit ranges and lakh |
| Outdoor places on rainy days when budget used all critic rounds | rain repair always runs in code |
| "10 jun 2027" as a follow-up was ignored | parser gets what is known and what was asked |
| "From Delhi" ignored; then a prompt change dropped the destination | reworded prompt + code fallback, re-checked |

Open items from v2: a rainy day can still get an outdoor place when every indoor place is used on other days (needs a
swap across days), and one explicit date range is still read one day short.

## 10. Not built on purpose

Bookings, payments, accounts and live flight/hotel prices (no free, keyless API since Amadeus closed its free tier in
2026). The mock data is labelled as sample data in the app and in the PDF.
