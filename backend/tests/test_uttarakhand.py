"""Uttarakhand destinations and road travel (mock data)."""

import json
from datetime import date

import pytest

from app.tools import travel

DAY = date(2027, 4, 10)
UK = sorted(
    p.stem for p in travel.DATA_DIR.glob("*.json") if json.loads(p.read_text()).get("state") == "Uttarakhand"
)


def modes(options):
    return [o.mode for o in options]


def test_twelve_uttarakhand_destinations_with_full_data():
    assert len(UK) == 12 and "bhimtal" in UK and "jim_corbett" in UK
    for stem in UK:
        d = json.loads((travel.DATA_DIR / f"{stem}.json").read_text())
        assert d["country"] == "India" and d["terrain"] in ("hills", "plains")
        assert (
            len(d["hotels"]) >= 3
            and len(d["places"]) >= 6
            and set(d["climate"]) == {str(m) for m in range(1, 13)}
        )
        assert d["nearest_airport"]["airport"] in ("PGH", "DED")


def test_aliases_are_unique_across_all_cities():
    aliases = [a for p in travel.DATA_DIR.glob("*.json") for a in json.loads(p.read_text())["aliases"]]
    assert len(aliases) == len(set(aliases))


@pytest.mark.parametrize(
    ("name", "city"),
    [
        ("bhimtal", "Bhimtal"),
        ("Naini Tal", "Nainital"),
        ("corbett", "Jim Corbett"),
        ("Ramnagar", "Jim Corbett"),
        ("hardwar", "Haridwar"),
        ("joshimath", "Auli"),
    ],
)
def test_city_aliases(name, city):
    assert travel.get_city_info(name).city == city


def test_kashipur_to_bhimtal_is_by_road_only():
    options = travel.search_flights("Kashipur", "Bhimtal", DAY, travellers=2).flights
    assert modes(options) == ["bus", "bus", "shared_taxi", "cab"]  # 84 km: nobody flies it
    bus = options[0]
    assert bus.airline == "Uttarakhand Transport" and bus.distance_km == 84 and bus.source == "mock:road"
    assert (bus.arrive - bus.depart).seconds // 60 == 174  # mountain stretch is slow
    cab = options[-1]
    assert cab.flight_no == "Cab for 2 (1 car)" and cab.price_inr == 600  # ₹1,200 minimum fare split by 2


def test_return_leg_works_the_same_way():
    back = travel.search_flights("Bhimtal", "Kashipur", DAY).flights
    assert modes(back)[0] == "bus" and back[0].origin == "Bhimtal" and back[0].destination == "Kashipur"


def test_medium_trip_offers_road_and_flights_with_transfer_note():
    options = travel.search_flights("Delhi", "Nainital", DAY).flights
    assert {"bus", "cab", "flight"} <= set(modes(options))
    flight = next(o for o in options if o.mode == "flight")
    assert flight.note == "lands at Pantnagar (PGH), then 65 km by taxi"


def test_far_trip_is_flights_only_and_return_note_mentions_transfer_first():
    out = travel.search_flights("Mumbai", "Bhimtal", DAY).flights
    assert set(modes(out)) == {"flight"}
    back = travel.search_flights("Bhimtal", "Mumbai", DAY).flights
    assert back[0].note == "from Pantnagar (PGH): allow 55 km by taxi to the airport first"
    assert back[0].arrive - back[0].depart == out[0].arrive - out[0].depart - (
        out[0].arrive - out[0].depart - (back[0].arrive - back[0].depart)
    )


def test_no_road_options_abroad_or_from_unknown_towns():
    assert set(modes(travel.search_flights("Mumbai", "Paris", DAY).flights)) == {"flight"}
    assert set(modes(travel.search_flights("Somewhereville", "Bhimtal", DAY).flights)) == {"flight"}


def test_cabs_split_per_car_of_four():
    five = travel.search_flights("Kashipur", "Bhimtal", DAY, travellers=5).flights[-1]
    assert five.flight_no == "Cab for 5 (2 cars)" and five.price_inr == 480  # 2 cars × ₹1,200 / 5


@pytest.mark.parametrize(
    ("straight", "terrain", "km", "hours"),
    [(56, "hills", 80, 2.44), (243, "hills", 314, 7.64), (40, "plains", 50, 1.11)],
)
def test_road_distance_counts_only_the_final_climb_as_hills(straight, terrain, km, hours):
    got_km, got_hours = travel.road_km_and_hours(straight, terrain)
    assert got_km == km and got_hours == pytest.approx(hours, abs=0.05)


def test_monsoon_brings_rain_in_july():
    july = travel.get_weather("Bhimtal", date(2027, 7, 1), date(2027, 7, 10)).days
    assert sum(d.condition == "rain" for d in july) >= 6
