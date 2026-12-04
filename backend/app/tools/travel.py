"""Travel tools backed by mock JSON data. Same signatures the real-API versions will have later."""

import json
import math
import random
import re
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


def find_place(text: str) -> str | None:
    """The first place we have data for that the text names ("weather in bhimtal?" -> "Bhimtal")."""
    words = re.sub(r"[^a-z ]", " ", text.lower())
    hits = [
        (m.start(), d["city"])
        for alias, d in _cities().items()
        if (m := re.search(rf"\b{re.escape(alias)}\b", words))
    ]
    return min(hits)[1] if hits else None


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


# Departure towns that are not destinations themselves: approximate town-centre coordinates.
# shortcut: a fixed table (Uttarakhand + nearby towns + big cities); add rows or a geocoder for more.
ORIGINS = {
    "kashipur": (29.2104, 78.9619),
    "haldwani": (29.2183, 79.5130),
    "rudrapur": (28.9845, 79.4000),
    "kathgodam": (29.2667, 79.5333),
    "kichha": (28.9120, 79.5200),
    "pantnagar": (29.0336, 79.4737),
    "bazpur": (29.1500, 79.1500),
    "jaspur": (29.2800, 78.8300),
    "khatima": (28.9200, 79.9700),
    "tanakpur": (29.0700, 80.1100),
    "roorkee": (29.8543, 77.8880),
    "kotdwar": (29.7466, 78.5226),
    "pithoragarh": (29.5829, 80.2182),
    "bageshwar": (29.8390, 79.7710),
    "champawat": (29.3361, 80.0910),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "noida": (28.5355, 77.3910),
    "gurgaon": (28.4595, 77.0266),
    "gurugram": (28.4595, 77.0266),
    "ghaziabad": (28.6692, 77.4538),
    "meerut": (28.9845, 77.7064),
    "moradabad": (28.8386, 78.7733),
    "bareilly": (28.3670, 79.4304),
    "rampur": (28.8150, 79.0250),
    "saharanpur": (29.9680, 77.5460),
    "chandigarh": (30.7333, 76.7794),
    "lucknow": (26.8467, 80.9462),
    "agra": (27.1767, 78.0081),
    "jaipur": (26.9124, 75.7873),
    "hyderabad": (17.3850, 78.4867),
    "mumbai": (19.0760, 72.8777),
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "chennai": (13.0827, 80.2707),
    "kolkata": (22.5726, 88.3639),
    "pune": (18.5204, 73.8567),
    "ahmedabad": (23.0225, 72.5714),
}
MAX_ROAD_KM = 600  # longer than this by road: flights only
MIN_FLIGHT_KM = 250  # shorter than this: road only (nobody flies Kashipur → Bhimtal)
# (road km per straight-line km, average km/h): mountain roads wind and are slow
HILLS, PLAINS = (1.5, 30), (1.25, 45)
HILL_STRETCH_KM = 40  # a hill town's climb: only the last ~40 km (straight-line) are mountain road


def road_km_and_hours(straight_km: float, terrain: str) -> tuple[int, float]:
    hill = min(straight_km, HILL_STRETCH_KM) if terrain == "hills" else 0
    hill_road, plain_road = hill * HILLS[0], (straight_km - hill) * PLAINS[0]
    return round(hill_road + plain_road), round(hill_road / HILLS[1] + plain_road / PLAINS[1], 2)


def _coords(place: str) -> tuple[float, float] | None:
    key = place.split(",")[0].strip().lower()
    if key in _cities():
        return _cities()[key]["lat"], _cities()[key]["lon"]
    return ORIGINS.get(key)


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    (lat1, lon1), (lat2, lon2) = (tuple(map(math.radians, p)) for p in (a, b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def _in_india(place: str) -> bool:
    key = place.split(",")[0].strip().lower()
    return key in ORIGINS or (key in _cities() and _cities()[key]["country"] == "India")


def _road_options(
    origin: str, destination: str, day: date, travellers: int, km: int, hours: float, state: str | None
) -> list[FlightOption]:
    """Bus, shared taxi and private cab, priced per person (mock fares per km)."""
    cabs = math.ceil(travellers / 4)
    bus = "Uttarakhand Transport" if state == "Uttarakhand" else "State transport"
    rows = [  # (operator, label, mode, departs, duration factor, price per person)
        (bus, "Ordinary bus", "bus", "06:00", 1.15, max(80, round(km * 1.6))),
        (bus, "Ordinary bus", "bus", "13:00", 1.15, max(80, round(km * 1.6))),
        ("Shared taxi", "Shared jeep / taxi", "shared_taxi", "08:00", 1.0, max(150, round(km * 3.5))),
        (
            "Private cab",
            f"Cab for {travellers} ({cabs} car{'s' if cabs > 1 else ''})",
            "cab",
            "09:00",
            0.9,
            math.ceil(cabs * max(1200, km * 13) / travellers),
        ),
    ]
    out = []
    for operator, label, mode, departs, slower, price in rows:
        depart = datetime.combine(day, time.fromisoformat(departs))
        out.append(
            FlightOption(
                airline=operator,
                flight_no=label,
                origin=origin,
                destination=destination,
                depart=depart,
                arrive=depart + timedelta(hours=round(hours * slower, 2)),
                stops=0,
                price_inr=price,
                mode=mode,
                distance_km=km,
                source=f"{SOURCE}:road",
            )
        )
    return out


def get_city_info(city: str) -> CityInfo:
    """Basic facts about a destination: country, currency and typical daily food cost."""
    d = _city(city)
    return CityInfo(
        city=d["city"], country=d["country"], currency=d["currency"], food_per_day_inr=d["food_per_day_inr"]
    )


def search_flights(origin: str, destination: str, date: date, travellers: int = 1) -> FlightSearch:
    """Ways to travel between two places on a date (YYYY-MM-DD), prices per person in INR, one way.

    Short trips in India come back as road options (bus, shared taxi, private cab); long trips as flights.
    origin and destination are place names like "Kashipur" or "Bhimtal", not airport codes.
    Call it twice for a return trip: once there, once back with origin and destination swapped.
    """
    # shortcut: mock data knows routes to/from its destinations; the other end can be any place name.
    try:
        d, outbound = _city(destination), True
    except ToolInputError:
        d, outbound = _city(origin), False  # return leg: the known city is the origin
    options = []
    a, b = _coords(origin), _coords(destination)
    road_km = None
    if a and b and _in_india(origin) and _in_india(destination):
        road_km, hours = road_km_and_hours(_km(a, b), d.get("terrain", "plains"))
        if road_km <= MAX_ROAD_KM:
            options += _road_options(origin, destination, date, travellers, road_km, hours, d.get("state"))
    if road_km is None or road_km > MIN_FLIGHT_KM:
        options += _flights(d, origin, destination, date, outbound)
    if not options:
        raise ToolInputError(f"no way found to travel from {origin} to {destination}")
    return FlightSearch(flights=options)


def _flights(d: dict, origin: str, destination: str, day: date, outbound: bool) -> list[FlightOption]:
    airport = d.get("nearest_airport")  # hill towns: fly to the nearest airport, then a taxi
    transfer_km = airport["transfer_km"] if airport else 0
    transfer = timedelta(hours=round(transfer_km / (HILLS if d.get("terrain") == "hills" else PLAINS)[1], 1))
    flights = []
    for f in d["flights"]:
        depart = datetime.combine(day, time.fromisoformat(f["depart"]))
        arrive = depart + timedelta(minutes=f["duration_min"])
        note = None
        if airport:
            where = f"{airport['city']} ({airport['airport']})"
            note = (
                f"lands at {where}, then {transfer_km} km by taxi"
                if outbound
                else f"from {where}: allow {transfer_km} km by taxi to the airport first"
            )
            if outbound:
                arrive += transfer
        flights.append(
            FlightOption(
                airline=f["airline"],
                flight_no=f"{f['code']} {f['number'] if outbound else f['number'] + 1}",
                origin=origin,
                destination=destination,
                depart=depart,
                arrive=arrive,
                stops=f["stops"],
                price_inr=f["price_inr"],
                note=note,
                source=f"{SOURCE}:flights",
            )
        )
    return flights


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
