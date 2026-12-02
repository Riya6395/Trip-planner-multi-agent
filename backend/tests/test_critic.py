from datetime import date, datetime

from langgraph.graph import END

from app.agents.budget import summarise
from app.agents.critic import MAX_ROUNDS, cost_owner, critic_agent, explain, find_issues, route_after_critic
from app.models import DayPlan, FlightOption, HotelChoice, HotelOption
from app.tools import travel
from tests.conftest import GOA, state_for

T = datetime(2027, 1, 10)
FLIGHT = FlightOption(
    airline="X",
    flight_no="X1",
    origin="A",
    destination="B",
    depart=T,
    arrive=T,
    stops=0,
    price_inr=4000,
    source="t",
)
HOTEL = HotelChoice(
    hotel=HotelOption(name="H", area="A", rating=4, price_per_night_inr=5000, source="t"),
    nights=3,
    rooms=1,
    total_inr=15000,
)
BEACH, MUSEUM = (
    next(p for p in travel.search_places("Goa").places if p.name == n)
    for n in ("Baga Beach", "Goa State Museum")
)


def day(weather="sunny", activities=(MUSEUM,)):
    return DayPlan(date=date(2027, 1, 10), weather=weather, activities=list(activities), cost_inr=0)


def good_state(**overrides):
    budget = summarise(100000, flights_inr=16000, hotel_inr=15000, activities_inr=0, food_inr=12000)
    return {
        **state_for(GOA, outbound=FLIGHT, inbound=FLIGHT, hotel=HOTEL, days=[day()], budget=budget),
        **overrides,
    }


# --- find_issues ---


def test_good_plan_has_no_issues():
    assert find_issues(good_state()) == []


def test_missing_parts_come_first_and_go_to_their_agent():
    issues = find_issues(good_state(inbound=None, hotel=None))
    assert [(i.agent, i.message) for i in issues] == [
        ("flight", "no flight was chosen for one or both legs"),
        ("hotel", "no hotel was chosen"),
    ]


def test_day_trip_does_not_need_a_hotel():
    same_day = GOA.model_copy(update={"end_date": GOA.start_date})
    assert find_issues(good_state(request=same_day, hotel=None)) == []


def test_rain_and_empty_days_go_to_itinerary():
    issues = find_issues(good_state(days=[day("rain", [BEACH, MUSEUM]), day(activities=[])]))
    assert [i.agent for i in issues] == ["itinerary", "itinerary"]
    assert "'Baga Beach' is outdoor but rain is expected" in issues[0].message
    assert "no activities planned" in issues[1].message


def test_over_budget_goes_to_biggest_cost_not_yet_cut():
    over = summarise(30000, flights_inr=16000, hotel_inr=15000, activities_inr=2000, food_inr=12000)
    assert cost_owner(over, []) == "flight"
    assert cost_owner(over, ["flight"]) == "hotel"
    assert cost_owner(over, ["flight", "hotel"]) == "itinerary"
    assert cost_owner(over, ["flight", "hotel", "itinerary"]) is None  # only food left: nobody can fix
    issue = find_issues(good_state(budget=over))[0]
    assert issue.over_budget_by == 15000 and issue.message == "over budget by ₹15,000"


# --- critic_agent ---


def test_passing_plan_ends_with_clean_review():
    out = critic_agent(good_state())
    assert out["next"] == END and out["review"].passed and out["review"].rounds == 0


def test_sends_work_back_with_feedback():
    out = critic_agent(good_state(days=[day("rain", [BEACH])]))
    assert out["next"] == "revise_itinerary" and out["revision"] == 1
    assert out["feedback"] == {"itinerary": ["2027-01-10: 'Baga Beach' is outdoor but rain is expected"]}
    assert out["history"][0].startswith("Round 1: sent itinerary agent back")
    assert "allocation" not in out  # not a cost problem


def test_over_budget_tightens_that_agents_allocation():
    over = summarise(40000, flights_inr=16000, hotel_inr=15000, activities_inr=2000, food_inr=12000)
    out = critic_agent(good_state(budget=over))
    assert out["next"] == "revise_flight" and out["cost_cut"] == ["flight"]
    assert out["allocation"]["flights"] == 16000 - 5000  # spent minus overspend
    assert out["allocation"]["hotel"] == good_state()["allocation"]["hotel"]  # others untouched


def test_stops_after_max_rounds_and_lists_remaining_issues():
    out = critic_agent(good_state(days=[day("rain", [BEACH])], revision=MAX_ROUNDS, history=["r1", "r2"]))
    assert out["next"] == END
    assert not out["review"].passed and out["review"].rounds == MAX_ROUNDS
    assert out["review"].history == ["r1", "r2"] and len(out["review"].issues) == 1


def test_unfixable_overspend_ends_instead_of_looping():
    food_only = summarise(10000, flights_inr=0, hotel_inr=0, activities_inr=0, food_inr=12000)
    out = critic_agent(good_state(budget=food_only))
    assert out["next"] == END and out["review"].issues == ["over budget by ₹2,000"]


def test_route_follows_critic_decision():
    assert route_after_critic({"next": "revise_hotel"}) == "revise_hotel"


# --- never accept a worse plan ---


def test_records_best_version_when_sending_work_back():
    out = critic_agent(good_state(days=[day("rain", [BEACH])]))
    assert out["best"]["round"] == 0 and len(out["best"]["issues"]) == 1
    assert out["best"]["plan"]["days"][0].activities == [BEACH]


def test_restores_earlier_version_when_revisions_made_it_worse():
    earlier = {"round": 1, "issues": [], "plan": {"days": [day()], "hotel": HOTEL}}
    worse = good_state(
        days=[day("rain", [BEACH]), day(activities=[])],
        revision=MAX_ROUNDS,
        best=earlier,
        history=["Round 1: ...", "Round 2: ..."],
    )
    out = critic_agent(worse)
    assert out["next"] == END and out["review"].passed
    assert out["days"] == [day()] and out["hotel"] == HOTEL
    assert out["review"].history[-1] == "Kept the round 1 version: later revisions had more problems"


def test_keeps_latest_version_when_it_is_not_worse():
    earlier = {"round": 0, "issues": find_issues(good_state(days=[day("rain", [BEACH])])), "plan": {}}
    out = critic_agent(good_state(revision=1, best=earlier))
    assert "days" not in out and out["review"].passed


# --- one-line reason when the critic gives up ---


def over(food=12000, activities=0, flights=16000, hotel=15000, budget=40000):
    return summarise(budget, flights_inr=flights, hotel_inr=hotel, activities_inr=activities, food_inr=food)


def test_no_reason_when_passed():
    assert explain([], good_state(), 0) is None
    assert critic_agent(good_state())["review"].reason is None


def test_reported_case_flights_cut_user_chose_hotel_free_activities():
    state = good_state(budget=over(budget=40500), cost_cut=["flight", "hotel"], locked=["hotel"])
    out = critic_agent({**state, "revision": 1})
    assert out["next"] == END and not out["review"].passed
    assert out["review"].reason == (
        "Over budget by ₹2,500: flights were already cut to the cheapest, you chose the hotel, "
        "activities are free and food (₹12,000) can't be cut."
    )


def test_budget_reason_when_everything_was_cut():
    state = good_state(budget=over(activities=2000), cost_cut=["flight", "hotel", "itinerary"])
    assert explain(find_issues(state), state, 1) == (
        "Over budget by ₹5,000: flights were already cut to the cheapest, the hotel was already cut, "
        "paid activities were already swapped out and food (₹12,000) can't be cut."
    )


def test_reason_when_rounds_ran_out():
    state = good_state(days=[day("rain", [BEACH])])
    assert explain(find_issues(state), state, MAX_ROUNDS).endswith(
        f"the critic used all {MAX_ROUNDS} revision rounds."
    )


def test_reason_for_rain_and_extra_issue_count():
    state = good_state(days=[day("rain", [BEACH]), day(activities=[])])
    issues = [i._replace(agent=None) for i in find_issues(state)]  # nothing fixable left
    assert explain(issues, state, 1) == (
        "2027-01-10: 'Baga Beach' is outdoor but rain is expected (+1 more): "
        "there aren't enough indoor places for every rainy day."
    )


def test_approval_marks_users_hotel_as_locked():
    from app.agents.approval import apply_decision
    from app.tools import travel as t

    hotels = t.search_hotels("Goa", GOA.start_date, GOA.end_date).hotels
    out = apply_decision(good_state(hotel_options=hotels), {"hotel": "Colva Beach Retreat"})
    assert out["locked"] == ["hotel"]


def test_reason_says_user_chose_the_flights():
    state = good_state(budget=over(budget=40500), cost_cut=["flight", "hotel"], locked=["flight", "hotel"])
    assert explain(find_issues(state), state, 0).startswith(
        "Over budget by ₹2,500: you chose the flights, you chose the hotel"
    )
