from datetime import date

import pytest

from app.tools import travel


def test_city_info_resolves_aliases_and_case():
    assert travel.get_city_info("tokyo").city == "Tokyo"
    assert travel.get_city_info("Japan").currency == "JPY"
    assert travel.get_city_info("  Panaji, India ").city == "Goa"


def test_unknown_city_lists_supported_ones():
    with pytest.raises(travel.ToolInputError, match="Mock data covers: Almora, Auli, Bhimtal, .*Tokyo"):
        travel.get_city_info("Atlantis")


def test_outbound_and_return_flights():
    out = travel.search_flights("Hyderabad", "Goa", date(2027, 1, 10)).flights
    back = travel.search_flights("Goa", "Hyderabad", date(2027, 1, 14)).flights
    assert len(out) == 4 and out[0].flight_no == "6E 6411" and back[0].flight_no == "6E 6412"
    assert out[0].depart.date() == date(2027, 1, 10) and out[0].arrive > out[0].depart
    assert back[0].origin == "Goa" and all(f.source == "mock:flights" for f in out)


def test_flights_between_unknown_cities_fail():
    with pytest.raises(travel.ToolInputError):
        travel.search_flights("Delhi", "Mumbai", date(2027, 1, 10))


def test_hotels_reject_reversed_or_too_long_stays():
    assert len(travel.search_hotels("Paris", date(2027, 5, 1), date(2027, 5, 3)).hotels) == 5
    with pytest.raises(travel.ToolInputError, match="before start"):
        travel.search_hotels("Paris", date(2027, 5, 3), date(2027, 5, 1))
    with pytest.raises(travel.ToolInputError, match="longer than"):
        travel.search_hotels("Paris", date(2027, 5, 1), date(2027, 6, 30))


def test_weather_is_one_entry_per_day_and_repeatable():
    a = travel.get_weather("Goa", date(2027, 7, 1), date(2027, 7, 3)).days
    b = travel.get_weather("Goa", date(2027, 7, 1), date(2027, 7, 3)).days
    assert [d.date for d in a] == [date(2027, 7, 1), date(2027, 7, 2), date(2027, 7, 3)]
    assert a == b  # same trip, same weather


def test_weather_follows_climate():
    dry = travel.get_weather("Dubai", date(2027, 7, 1), date(2027, 7, 10)).days  # 0% rain in July
    assert all(d.condition == "sunny" for d in dry)
    wet = travel.get_weather("Goa", date(2027, 7, 1), date(2027, 7, 10)).days  # 90% monsoon
    assert sum(d.condition == "rain" for d in wet) >= 6


def test_places_put_interest_matches_first():
    places = travel.search_places("Tokyo", ["Temples", "museum"]).places
    matched = [p for p in places if p.matches_interests]
    assert places[: len(matched)] == matched  # all matches come first
    assert {"Senso-ji Temple", "teamLab Planets"} <= {p.name for p in matched}  # plural/case ignored


def test_places_without_interests():
    places = travel.search_places("Dubai").places
    assert len(places) == 12 and not any(p.matches_interests for p in places)


@pytest.mark.parametrize(
    ("word", "singular"),
    [
        ("beaches", "beach"),
        ("Churches", "church"),
        ("temples", "temple"),
        ("museums", "museum"),
        ("galleries", "gallery"),
        ("glasses", "glass"),
        ("food", "food"),
        (" Views ", "view"),
    ],
)
def test_plural_interests_are_normalised(word, singular):
    assert travel._singular(word) == singular


def test_beaches_interest_matches_beach_places():
    places = travel.search_places("Goa", ["beaches"]).places
    assert {p.name for p in places if p.matches_interests} == {"Baga Beach", "Palolem Beach"}


def test_find_place_names_known_places_in_free_text():
    from app.tools.travel import find_place

    assert find_place("what is the weather in bhimtal?") == "Bhimtal"
    assert find_place("weather in GOA please") == "Goa"
    assert find_place("how is the weather") is None
    assert find_place("") is None
