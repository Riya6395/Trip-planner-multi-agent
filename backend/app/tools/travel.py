"""Travel tools backed by mock JSON data. Same signatures the real-API versions will have later."""

import json
import random
from datetime import date, datetime, time, timedelta
from functools import cache
from pathlib import Path

from app.models import (
    CityInfo,
    DayWeather,
    FlightOption,
    FlightSearch,
    HotelOption,
    HotelSearch,
    Place,
    PlaceSearch,
    WeatherReport,
)

DATA_DIR = Path(__file__).parent / "mock_data"
SOURCE = "mock"
MAX_DAYS = 30


class ToolInputError(ValueError):
    """Bad input to a tool, e.g. a city we have no data for. The message is safe to show to the agent."""


@cache
def _cities() -> dict[str, dict]:
    data = [json.loads(p.read_text()) for p in sorted(DATA_DIR.glob("*.json"))]
    return {alias: d for d in data for alias in d["aliases"]}


def _city(name: str) -> dict:
    key = name.split(",")[0].strip().lower()
    if key not in _cities():
        known = sorted({d["city"] for d in _cities().values()})
        raise ToolInputError(f"No data for '{name}'. Mock data covers: {', '.join(known)}.")
    return _cities()[key]


def _days(start: date, end: date) -> list[date]:
    if end < start:
        raise ToolInputError("end date is before start date")
    if (end - start).days >= MAX_DAYS:
        raise ToolInputError(f"trips longer than {MAX_DAYS} days are not supported")
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _singular(word: str) -> str:
    word = word.strip().lower()
    if word.endswith(("ches", "shes", "xes", "sses")):
        return word[:-2]  # beaches, churches, boxes, glasses
    if word.endswith("ies"):
        return word[:-3] + "y"  # galleries
    return word[:-1] if word.endswith("s") and not word.endswith("ss") else word


def get_city_info(city: str) -> CityInfo:
    """Basic facts about a destination: country, currency and typical daily food cost."""
    d = _city(city)
    return CityInfo(
        city=d["city"], country=d["country"], currency=d["currency"], food_per_day_inr=d["food_per_day_inr"]
    )


def search_flights(origin: str, destination: str, date: date, travellers: int = 1) -> FlightSearch:
    """One-way flights between two cities on a date (YYYY-MM-DD), prices per person in INR.

    origin and destination are city names like "Hyderabad" or "Goa", not airport codes.
    Call it twice for a return trip: once there, once back with origin and destination swapped.
    """
    # shortcut: mock data only knows routes to/from its 4 cities; the other end can be any city name.
    try:
        d, outbound = _city(destination), True
    except ToolInputError:
        d, outbound = _city(origin), False  # return leg: the known city is the origin
    flights = []
    for f in d["flights"]:
        depart = datetime.combine(date, time.fromisoformat(f["depart"]))
        number = f["number"] if outbound else f["number"] + 1
        flights.append(
            FlightOption(
                airline=f["airline"],
                flight_no=f"{f['code']} {number}",
                origin=origin,
                destination=destination,
                depart=depart,
                arrive=depart + timedelta(minutes=f["duration_min"]),
                stops=f["stops"],
                price_inr=f["price_inr"],
                source=f"{SOURCE}:flights",
            )
        )
    return FlightSearch(flights=flights)


def search_hotels(city: str, check_in: date, check_out: date) -> HotelSearch:
    """Hotels in a city (city name, e.g. "Goa") for check_in/check_out dates (YYYY-MM-DD).

    Prices are per room per night in INR.
    """
    _days(check_in, check_out)
    return HotelSearch(hotels=[HotelOption(**h, source=f"{SOURCE}:hotels") for h in _city(city)["hotels"]])


def get_weather(city: str, start: date, end: date) -> WeatherReport:
    """Daily weather (sunny, cloudy or rain) for a city name between start and end dates (YYYY-MM-DD)."""
    d = _city(city)
    days = []
    for day in _days(start, end):
        clim = d["climate"][str(day.month)]
        # Seeded by city+date so the same trip always gets the same weather (stable tests and evals).
        rain = random.Random(f"{d['city']}-{day}").random() < clim["rain_chance"]
        condition = "rain" if rain else ("sunny" if clim["rain_chance"] < 0.25 else "cloudy")
        days.append(
            DayWeather(date=day, condition=condition, temp_c=clim["temp_c"], rain_chance=clim["rain_chance"])
        )
    return WeatherReport(days=days)


def search_places(city: str, interests: list[str] | None = None) -> PlaceSearch:
    """Things to do in a city (city name). Places matching the interests come first (matches_interests=true)."""
    wanted = {_singular(i) for i in interests or []}
    places = []
    for p in _city(city)["places"]:
        tags = {_singular(t) for t in p["tags"]} | {_singular(p["category"])}
        places.append(Place(**p, matches_interests=bool(wanted & tags), source=f"{SOURCE}:places"))
    places.sort(key=lambda p: not p.matches_interests)  # stable: keeps data order within each group
    return PlaceSearch(places=places)
