import zlib
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.pdf import directions_url, plan_pdf, safe
from tests.test_editor import plan as editor_plan

client = TestClient(app)


def pdf_text(data: bytes) -> str:
    """Text inside the PDF's (compressed) content streams, for assertions."""
    out = []
    for part in data.split(b"stream\n")[1:]:
        body = part.split(b"\nendstream")[0]
        try:
            out.append(zlib.decompress(body).decode("latin-1"))
        except zlib.error:
            out.append(body.decode("latin-1"))
    return "".join(out)


def test_pdf_has_trip_budget_and_every_day():
    data = plan_pdf(editor_plan())
    assert data.startswith(b"%PDF")
    text = pdf_text(data)
    for expected in (
        "Hyderabad to Goa",
        "Total Rs.",
        "Travel",
        "Itinerary",
        "Cost breakdown",
        "Directions",
        "Baga Beach",
        "Goan Cooking Class",
    ):
        assert expected in text


def test_pdf_links_each_day_to_google_maps_directions():
    data = plan_pdf(editor_plan())
    assert data.count(b"/URI (https://www.google.com/maps/dir/") == 2


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("₹500", "Rs. 500"),
        ("Kashipur → Bhimtal", "Kashipur -> Bhimtal"),
        ("Joshimath–Auli", "Joshimath-Auli"),
        ("Musée d'Orsay", "Musee d'Orsay"),
        ("Sensō-ji", "Senso-ji"),
        ("Tokyo 東京", "Tokyo "),
    ],
)
def test_text_is_made_safe_for_pdf_fonts(raw, clean):
    assert safe(raw) == clean


def test_directions_url_matches_the_app():
    from app.models import HotelChoice, HotelOption

    p = editor_plan()  # day 1: Baga Beach only, no hotel
    q = parse_qs(urlparse(directions_url(p, 0)).query)
    assert q["origin"] == q["destination"] == ["15.55889,73.75333"] and "waypoints" not in q
    hotel = HotelOption(
        name="Panjim Inn", area="Panaji", rating=4, price_per_night_inr=1, source="mock:hotels"
    )
    with_hotel = p.model_copy(update={"hotel": HotelChoice(hotel=hotel, nights=1, rooms=1, total_inr=1)})
    q = parse_qs(urlparse(directions_url(with_hotel, 0)).query)
    assert q["origin"] == q["destination"] == ["Panjim Inn, Goa"]
    assert q["waypoints"] == ["15.55889,73.75333"] and q["travelmode"] == ["driving"]


def test_pdf_handles_missing_parts():
    p = editor_plan().model_copy(update={"outbound": None, "inbound": None, "hotel": None, "review": None})
    text = pdf_text(plan_pdf(p))
    assert text.count("None found") == 2 and "Stay" not in text


def test_endpoint_returns_a_named_pdf_download():
    res = client.post("/api/plan/pdf", json=editor_plan().model_dump(mode="json"))
    assert res.status_code == 200 and res.headers["content-type"] == "application/pdf"
    assert res.headers["content-disposition"] == 'attachment; filename="trip-goa-2027-01-10.pdf"'
    assert res.content.startswith(b"%PDF")


def test_endpoint_rejects_a_plan_without_days():
    p = editor_plan().model_copy(update={"days": []}).model_dump(mode="json")
    assert client.post("/api/plan/pdf", json=p).status_code == 422
    assert client.post("/api/plan/pdf", json={"nope": 1}).status_code == 422


def test_failed_review_reason_is_noted_and_road_trips_show_distance():
    from app.models import CriticReview
    from app.tools import travel

    p = editor_plan()
    bus = travel.search_flights("Kashipur", "Bhimtal", p.request.start_date).flights[0]
    review = CriticReview(passed=False, rounds=1, reason="Over budget by Rs. 500: food can't be cut.")
    text = pdf_text(plan_pdf(p.model_copy(update={"outbound": bus, "review": review})))
    assert "Bus, 84 km" in text and "Uttarakhand Transport" in text
    assert "Note: Over budget by Rs. 500" in text
