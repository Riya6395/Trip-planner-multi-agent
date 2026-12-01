import pytest
from langchain_core.messages import AIMessage

from app.baseline.single_agent import AnswerDay, SingleAgentAnswer, _to_plan, run_single_agent
from tests.conftest import GOA
from tests.fakes import FakeTools

pytestmark = pytest.mark.anyio

ANSWER = SingleAgentAnswer(
    outbound_flight_no="QP 1327",
    inbound_flight_no="QP 1328",
    hotel_name="Panjim Inn Heritage",
    days=[
        AnswerDay(places=["Baga Beach"]),
        AnswerDay(places=["Fort Aguada"]),
        AnswerDay(places=["Se Cathedral"]),
        AnswerDay(places=["Palolem Beach"]),
    ],
)


class ToolCallingLLM:
    """Scripted model: first asks for tools, then stops; the final structured answer is fixed."""

    def __init__(self, calls, answer=ANSWER):
        self.turns = [AIMessage("", tool_calls=calls), AIMessage("done")]
        self.answer, self.bound, self.seen = answer, None, []

    def bind_tools(self, specs):
        self.bound = specs
        return self

    async def ainvoke(self, messages, config=None):
        self.seen.append(list(messages))
        return self.turns.pop(0) if self.turns else AIMessage("done")

    def with_structured_output(self, schema, **kwargs):
        outer = self

        class Final:
            async def ainvoke(self, messages, config=None):
                outer.seen.append(list(messages))
                return outer.answer

        return Final()


CALLS = [
    {
        "name": "search_flights",
        "args": {"origin": "Hyderabad", "destination": "Goa", "date": "2027-01-10"},
        "id": "1",
    },
    {
        "name": "search_flights",
        "args": {"origin": "Goa", "destination": "Hyderabad", "date": "2027-01-13"},
        "id": "2",
    },
    {
        "name": "search_hotels",
        "args": {"city": "Goa", "check_in": "2027-01-10", "check_out": "2027-01-13"},
        "id": "3",
    },
    {"name": "search_places", "args": {"city": "Goa", "interests": ["beaches"]}, "id": "4"},
]


async def test_builds_full_plan_from_tool_results(mcp_tools):
    llm = ToolCallingLLM(CALLS)
    plan = await run_single_agent(GOA, mcp_tools, llm)
    assert {t["function"]["name"] for t in llm.bound} >= {
        "search_flights",
        "search_places",
    }  # tools come from MCP
    assert plan.outbound.flight_no == "QP 1327" and plan.inbound.flight_no == "QP 1328"
    assert plan.hotel.hotel.name == "Panjim Inn Heritage" and plan.hotel.nights == 3
    assert [d.activities[0].name for d in plan.days] == [
        "Baga Beach",
        "Fort Aguada",
        "Se Cathedral",
        "Palolem Beach",
    ]
    assert plan.budget is not None and plan.review is None and plan.warnings == []
    assert plan.usage is not None


async def test_invented_names_are_kept_and_flagged(mcp_tools):
    answer = ANSWER.model_copy(
        update={"hotel_name": "Ghost Inn", "days": [AnswerDay(places=["Secret Lagoon"])]}
    )
    plan = await run_single_agent(GOA, mcp_tools, ToolCallingLLM(CALLS, answer))
    assert plan.hotel is None and plan.days[0].activities[0].source == "llm:invented"
    assert "Single agent: 'Secret Lagoon' (not in place search results)" in plan.warnings
    assert plan.days[1].activities == []  # it gave only one day


async def test_tool_errors_are_returned_to_the_model(mcp_tools):
    bad = [
        {
            "name": "search_flights",
            "args": {"origin": "HYD", "destination": "GOI", "date": "2027-01-10"},
            "id": "1",
        }
    ]
    llm = ToolCallingLLM(bad)
    plan = await run_single_agent(GOA, mcp_tools, llm)
    tool_reply = llm.seen[1][-1]
    assert tool_reply.content.startswith("Error: search_flights: No data for 'HYD'")
    assert plan.outbound is None  # it never found a flight


async def test_stops_after_max_steps(mcp_tools, monkeypatch):
    from app.baseline import single_agent

    monkeypatch.setattr(single_agent, "MAX_STEPS", 2)
    llm = ToolCallingLLM(CALLS[:1])
    llm.turns = [AIMessage("", tool_calls=CALLS[:1])] * 5  # never stops on its own
    await run_single_agent(GOA, mcp_tools, llm)
    assert len(llm.seen) == 3  # 2 tool-loop steps + the final answer


async def test_unsupported_city_is_rejected():
    tools = FakeTools(errors={"get_city_info": "No data for 'Atlantis'"})
    plan = await _to_plan(GOA.model_copy(update={"destination": "Atlantis"}), ANSWER, {}, tools)
    assert plan.days == [] and plan.warnings[0].startswith("Supervisor: cannot plan this trip")
