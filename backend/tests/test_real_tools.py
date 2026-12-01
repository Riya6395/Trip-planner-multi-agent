"""Real-data tools with the HTTP layer faked: no network calls in tests."""

from datetime import date

import httpx
import pytest

from app.tools import real
from app.tools.travel import ToolInputError

TODAY = date(2026, 12, 1)


class FakeHTTP:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.calls = payload, error, []

    def __call__(self, url, params, headers, timeout):
        self.calls.append((url, params, headers))
        if self.error:
            raise self.error
        return httpx.Response(200, json=self.payload, request=httpx.Request("GET", url))


@pytest.fixture(autouse=True)
def no_cache(monkeypatch):
    real._places_near.cache_clear()
    monkeypatch.setattr(real.settings, "openweather_api_key", None)  # Open-Meteo paths unless a test opts in


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Art museum in Paris, France", ("museum", False)),
        ("Buddhist temple in Tokyo", ("temple", False)),
        ("Beach in Goa, India", ("beach", True)),
        ("Public park in Dubai", ("nature", True)),
        ("Metro station in Paris, France", None),
        ("1871 revolutionary city council", None),
        ("", None),
    ],
)
def test_classify_keeps_only_visitable_places(description, expected):
    assert real.classify(description) == expected


def test_far_trip_uses_last_years_observations(monkeypatch):
    fake = FakeHTTP({"daily": {"temperature_2m_mean": [26.4, 27.6], "precipitation_sum": [25.0, 0.0]}})
    monkeypatch.setattr(real.httpx, "get", fake)
    days = real.get_weather("Goa", date(2027, 7, 1), date(2027, 7, 2), today=TODAY).days
    url, params, headers = fake.calls[0]
    assert "archive-api" in url and params["start_date"] == "2026-07-01"  # same dates, a year earlier
    assert [(d.condition, d.temp_c, d.rain_chance) for d in days] == [("rain", 26, 1.0), ("sunny", 28, 0.0)]
    assert headers["User-Agent"].startswith("trip-planner-demo")


def test_soon_trip_uses_forecast(monkeypatch):
    fake = FakeHTTP({"daily": {"temperature_2m_mean": [8.0], "precipitation_probability_max": [30]}})
    monkeypatch.setattr(real.httpx, "get", fake)
    [day] = real.get_weather("Paris", date(2026, 12, 3), date(2026, 12, 3), today=TODAY).days
    assert "api.open-meteo.com/v1/forecast" in fake.calls[0][0]
    assert (day.condition, day.rain_chance) == ("cloudy", 0.3)


def test_recent_dates_go_back_two_years_when_archive_lags(monkeypatch):
    fake = FakeHTTP({"daily": {"temperature_2m_mean": [20.0], "precipitation_sum": [0.0]}})
    monkeypatch.setattr(real.httpx, "get", fake)
    real.get_weather("Dubai", date(2027, 11, 28), date(2027, 11, 28), today=TODAY)
    assert fake.calls[0][1]["start_date"] == "2025-11-28"  # 2026-11-28 is too recent for the archive


def test_places_from_wikipedia_are_filtered_and_ranked(monkeypatch):
    pages = [
        {"title": "Paris", "description": "Capital of France"},
        {
            "title": "Louvre",
            "description": "Art museum in Paris",
            "coordinates": [{"lat": 48.86, "lon": 2.34}],
        },
        {"title": "Châtelet station", "description": "Metro station in Paris"},
        {"title": "Luxembourg Garden", "description": "Public garden in Paris"},
    ]
    monkeypatch.setattr(real.httpx, "get", FakeHTTP({"query": {"pages": pages}}))
    places = real.search_places("Paris", ["museums"]).places
    assert [p.name for p in places] == ["Louvre", "Luxembourg Garden"]
    assert places[0].matches_interests and not places[0].outdoor and places[1].outdoor
    assert (places[0].lat, places[0].lon) == (48.86, 2.34) and places[1].lat is None  # coords only when known
    assert all(p.source == "real:wikipedia" for p in places)


def test_no_visitable_places_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(
        real.httpx, "get", FakeHTTP({"query": {"pages": [{"title": "X", "description": "Town"}]}})
    )
    with pytest.raises(ToolInputError, match="no visitor places found near Goa"):
        real.search_places("Goa")


def test_network_failure_is_a_clear_tool_error(monkeypatch):
    monkeypatch.setattr(real.httpx, "get", FakeHTTP(error=httpx.ConnectTimeout("slow")))
    with pytest.raises(ToolInputError, match="real data source unavailable \\(ConnectTimeout\\)"):
        real.get_weather("Goa", date(2027, 7, 1), date(2027, 7, 2), today=TODAY)


def test_openweather_used_for_trips_within_its_forecast(monkeypatch):
    monkeypatch.setattr(real.settings, "openweather_api_key", "test-key")
    slots = [
        {"dt_txt": "2026-12-02 09:00:00", "main": {"temp": 30.0}, "pop": 0.1},
        {"dt_txt": "2026-12-02 15:00:00", "main": {"temp": 26.0}, "pop": 0.7},
        {"dt_txt": "2026-12-03 09:00:00", "main": {"temp": 29.0}, "pop": 0.0},
    ]
    fake = FakeHTTP({"list": slots})
    monkeypatch.setattr(real.httpx, "get", fake)
    days = real.get_weather("Goa", date(2026, 12, 2), date(2026, 12, 3), today=TODAY).days
    assert "openweathermap.org" in fake.calls[0][0] and fake.calls[0][1]["appid"] == "test-key"
    assert [(d.condition, d.temp_c, d.rain_chance) for d in days] == [("rain", 28, 0.7), ("sunny", 29, 0.0)]


def test_openweather_skipped_for_far_trips(monkeypatch):
    monkeypatch.setattr(real.settings, "openweather_api_key", "test-key")
    fake = FakeHTTP({"daily": {"temperature_2m_mean": [26.0], "precipitation_sum": [0.0]}})
    monkeypatch.setattr(real.httpx, "get", fake)
    real.get_weather("Goa", date(2027, 7, 1), date(2027, 7, 1), today=TODAY)
    assert "open-meteo" in fake.calls[0][0]
