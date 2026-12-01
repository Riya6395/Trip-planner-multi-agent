"""Real data for the travel tools (DATA_SOURCE=real):

- Weather: OpenWeather's 5-day forecast when OPENWEATHER_API_KEY is set and the trip fits in it;
  otherwise Open-Meteo (free): its forecast up to 15 days out, and for later trips what actually
  happened on the same dates last year (a historical observation, not a forecast).
- Places: Wikipedia GeoSearch around the city, filtered to things a visitor can go to.

Flights and hotels stay on mock data: there is no free, keyless flight/hotel API (see docs/DESIGN.md).
"""

from collections import defaultdict
from datetime import date, timedelta
from functools import cache

import httpx

from app.config import settings
from app.models import DayWeather, Place, PlaceSearch, WeatherReport
from app.tools.travel import ToolInputError, _city, _days, _singular

USER_AGENT = "trip-planner-demo/0.1 (portfolio project)"
TIMEOUT = 15
FORECAST_DAYS = 15
OPENWEATHER_DAYS = 5

# (keyword in Wikipedia's short description, category, outdoor)
KINDS = [
    ("museum", "museum", False),
    ("gallery", "museum", False),
    ("cathedral", "church", False),
    ("basilica", "church", False),
    ("church", "church", False),
    ("temple", "temple", False),
    ("shrine", "temple", False),
    ("mosque", "mosque", False),
    ("palace", "palace", False),
    ("theatre", "culture", False),
    ("opera", "culture", False),
    ("mall", "shopping", False),
    ("department store", "shopping", False),
    ("market", "market", True),
    ("fort", "history", True),
    ("castle", "history", True),
    ("monument", "history", True),
    ("memorial", "history", True),
    ("tower", "views", True),
    ("fountain", "landmark", True),
    ("square", "landmark", True),
    ("bridge", "landmark", True),
    ("park", "nature", True),
    ("garden", "nature", True),
    ("beach", "beach", True),
    ("waterfall", "nature", True),
    ("zoo", "nature", True),
    ("aquarium", "nature", False),
    ("island", "nature", True),
]
SKIP = (
    "station",
    "arrondissement",
    "prison",
    "hospital",
    "festival",
    "siege",
    "university",
    "school",
    "company",
    "organization",
    "organisation",
    "institute",
    "timeline",
    "district",
    "ward",
    "neighbourhood",
    "street",
    "road",
    "battle",
    "war ",
    "election",
    "hotel",
)


def _get(url: str, params: dict) -> dict:
    try:
        res = httpx.get(url, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
        res.raise_for_status()
        return res.json()
    except httpx.HTTPError as e:
        raise ToolInputError(f"real data source unavailable ({type(e).__name__}); try again later") from e


def classify(description: str | None) -> tuple[str, bool] | None:
    """(category, outdoor) for a visitable place, or None for things a tourist does not visit."""
    d = (description or "").lower()
    if not d or any(s in d for s in SKIP):
        return None
    return next(((cat, outdoor) for word, cat, outdoor in KINDS if word in d), None)


def _condition(p: float) -> str:
    return "rain" if p >= 0.5 else ("cloudy" if p >= 0.2 else "sunny")


def _openweather(c: dict, days: list[date]) -> WeatherReport:
    """3-hour forecast slots grouped per day: highest rain probability, average temperature."""
    data = _get(
        "https://api.openweathermap.org/data/2.5/forecast",
        {"lat": c["lat"], "lon": c["lon"], "units": "metric", "appid": settings.openweather_api_key},
    )
    by_day: dict[date, list[dict]] = defaultdict(list)
    for slot in data["list"]:
        by_day[date.fromisoformat(slot["dt_txt"][:10])].append(slot)
    out = []
    for d in days:
        slots = by_day.get(d)
        if not slots:  # beyond the forecast window
            raise ToolInputError(f"no OpenWeather forecast for {d}")
        p = max(s.get("pop", 0) for s in slots)
        temp = sum(s["main"]["temp"] for s in slots) / len(slots)
        out.append(DayWeather(date=d, condition=_condition(p), temp_c=round(temp), rain_chance=round(p, 2)))
    return WeatherReport(days=out)


def get_weather(city: str, start: date, end: date, today: date | None = None) -> WeatherReport:
    """Daily weather (sunny, cloudy or rain): forecast when the trip is soon, else last year's same dates."""
    c = _city(city)
    start, end = date.fromisoformat(str(start)), date.fromisoformat(str(end))
    days = _days(start, end)
    today = today or date.today()
    if settings.openweather_api_key and start >= today and (end - today).days < OPENWEATHER_DAYS:
        return _openweather(c, days)
    soon = (end - today).days < FORECAST_DAYS
    if soon:
        data = _get(
            "https://api.open-meteo.com/v1/forecast",
            {
                "latitude": c["lat"],
                "longitude": c["lon"],
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "daily": "temperature_2m_mean,precipitation_probability_max",
                "timezone": "auto",
            },
        )["daily"]
        chances = [(p or 0) / 100 for p in data["precipitation_probability_max"]]
    else:
        shift = timedelta(days=365)
        while start - shift > today - timedelta(days=7):  # the archive lags a few days behind today
            shift += timedelta(days=365)
        data = _get(
            "https://archive-api.open-meteo.com/v1/archive",
            {
                "latitude": c["lat"],
                "longitude": c["lon"],
                "start_date": (start - shift).isoformat(),
                "end_date": (end - shift).isoformat(),
                "daily": "temperature_2m_mean,precipitation_sum",
                "timezone": "auto",
            },
        )["daily"]
        chances = [min(1.0, (mm or 0) / 10) for mm in data["precipitation_sum"]]  # 10 mm+ of rain → 1.0
    temps = data["temperature_2m_mean"]
    return WeatherReport(
        days=[
            DayWeather(
                date=d,
                condition="rain" if p >= 0.5 else ("cloudy" if p >= 0.2 else "sunny"),
                temp_c=round(t or 0),
                rain_chance=round(p, 2),
            )
            for d, t, p in zip(days, temps, chances, strict=False)
        ]
    )


@cache
def _places_near(lat: float, lon: float) -> tuple[tuple[str, str, float | None, float | None], ...]:
    data = _get(
        "https://en.wikipedia.org/w/api.php",
        {
            "action": "query",
            "generator": "geosearch",
            "ggscoord": f"{lat}|{lon}",
            "ggsradius": 10000,
            "ggslimit": 100,
            "prop": "description|coordinates",
            "colimit": "max",  # default returns coordinates for only 10 pages
            "format": "json",
            "formatversion": 2,
        },
    )
    out = []
    for p in data.get("query", {}).get("pages", []):
        coord = (p.get("coordinates") or [{}])[0]
        out.append((p["title"], p.get("description") or "", coord.get("lat"), coord.get("lon")))
    return tuple(out)


def search_places(city: str, interests: list[str] | None = None) -> PlaceSearch:
    """Things to do in a city (city name), from Wikipedia. Places matching the interests come first."""
    c = _city(city)
    wanted = {_singular(i) for i in interests or []}
    places = []
    for title, description, lat, lon in _places_near(c["lat"], c["lon"]):
        kind = classify(description)
        if kind is None:
            continue
        category, outdoor = kind
        words = {_singular(w) for w in description.lower().replace(",", " ").split()} | {category}
        places.append(
            Place(
                name=title,
                area=c["city"],
                category=category,
                tags=sorted(words & wanted) or [category],
                cost_inr=0,  # shortcut: Wikipedia has no prices; real ticket prices need a paid places API
                hours=2.0,
                outdoor=outdoor,
                matches_interests=bool(words & wanted),
                lat=lat,
                lon=lon,
                source="real:wikipedia",
            )
        )
    if not places:
        raise ToolInputError(f"no visitor places found near {c['city']}")
    places.sort(key=lambda p: not p.matches_interests)
    return PlaceSearch(places=places[:15])
