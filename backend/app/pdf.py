"""The finished trip plan as a downloadable PDF."""

import unicodedata
from urllib.parse import urlencode

from fpdf import FPDF, FontFace

from app.models import FlightOption, TripPlan

REPLACE = {"₹": "Rs. ", "→": "->", "–": "-", "—": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "…": "..."}
MODES = {"flight": "Flight", "bus": "Bus", "shared_taxi": "Shared taxi", "cab": "Cab"}


def safe(text: str) -> str:
    """The built-in PDF fonts only cover Latin-1: swap common symbols, strip accents, drop the rest."""
    for a, b in REPLACE.items():
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text)
    return text.encode("latin-1", "ignore").decode("latin-1")


def rs(n: int) -> str:
    return f"Rs. {n:,}"


def directions_url(plan: TripPlan, day_index: int) -> str:
    """Same route as the app's per-day link: hotel -> places in order -> hotel."""
    city = plan.request.destination or ""

    def where(name: str, lat: float | None, lon: float | None) -> str:
        return f"{lat},{lon}" if lat is not None and lon is not None else f"{name}, {city}"

    stops = [where(a.name, a.lat, a.lon) for a in plan.days[day_index].activities]
    if plan.hotel:
        hotel = f"{plan.hotel.hotel.name}, {city}"
        stops = [hotel, *stops, hotel]
    params = {"api": 1, "origin": stops[0], "destination": stops[-1], "travelmode": "driving"}
    if len(stops) > 2:
        params["waypoints"] = "|".join(stops[1:-1])
    return "https://www.google.com/maps/dir/?" + urlencode(params)


INDIGO, GREY, LIGHT = (79, 70, 229), (100, 116, 139), (238, 242, 255)
HEAD = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=INDIGO)


def _how(f: FlightOption) -> str:
    if f.mode != "flight":
        return f"{MODES.get(f.mode, f.mode)}, {f.distance_km} km"
    return "Flight, non-stop" if not f.stops else f"Flight, {f.stops} stop(s)"


def plan_pdf(plan: TripPlan) -> bytes:
    r = plan.request
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Header band
    pdf.set_fill_color(*INDIGO)
    pdf.rect(0, 0, 210, 30, style="F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(12, 7)
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 9, safe(f"{r.origin} to {r.destination}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(12)
    pdf.set_font("Helvetica", "", 11)
    people = f"{r.travellers} traveller{'s' if r.travellers != 1 else ''}"
    pdf.cell(0, 6, safe(f"{r.start_date:%d %b} - {r.end_date:%d %b %Y}  |  {people}"))
    pdf.set_text_color(0, 0, 0)
    pdf.set_y(36)

    def section(title: str) -> None:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(*INDIGO)
        pdf.cell(0, 8, title, new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 10)

    # Summary
    if plan.budget:
        b = plan.budget
        left = f"{rs(b.remaining_inr)} left" if b.within_budget else f"over by {rs(-b.remaining_inr)}"
        pdf.set_fill_color(*LIGHT)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(
            0,
            11,
            safe(f"  Total {rs(b.total_inr)} of {rs(b.budget_inr)}   ({left})"),
            fill=True,
            new_x="LMARGIN",
            new_y="NEXT",
        )

    section("Travel")
    with pdf.table(
        col_widths=(16, 66, 30, 30, 26), headings_style=HEAD, line_height=6, text_align="LEFT"
    ) as t:
        t.row(["", "How", "Departs", "Arrives", "Per person"])
        for label, f in (("Go", plan.outbound), ("Return", plan.inbound)):
            if f:
                t.row(
                    [
                        label,
                        safe(f"{_how(f)}\n{f.airline} {f.flight_no}"),
                        f"{f.depart:%d %b %H:%M}",
                        f"{f.arrive:%d %b %H:%M}",
                        rs(f.price_inr),
                    ]
                )
            else:
                t.row([label, "None found", "", "", ""])
    notes = [f.note for f in (plan.outbound, plan.inbound) if f and f.note]
    if notes:
        pdf.set_font("Helvetica", "I", 9)
        pdf.multi_cell(0, 5, safe("; ".join(notes)), new_x="LMARGIN", new_y="NEXT")

    if plan.hotel:
        h = plan.hotel
        section("Stay")
        pdf.multi_cell(
            0,
            6,
            safe(
                f"{h.hotel.name}, {h.hotel.area}  |  rated {h.hotel.rating}  |  "
                f"{h.nights} night(s), {h.rooms} room(s)  |  {rs(h.total_inr)}"
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    section("Itinerary")
    with pdf.table(
        col_widths=(14, 26, 18, 98, 24), headings_style=HEAD, line_height=6, text_align="LEFT"
    ) as t:
        t.row(["Day", "Date", "Weather", "Places", "Map"])
        for i, d in enumerate(plan.days):
            places = "\n".join(
                f"- {a.name}" + (f" ({rs(a.cost_inr)})" if a.cost_inr else "") for a in d.activities
            )
            row = t.row()
            for text in (str(i + 1), f"{d.date:%a %d %b}", d.weather, safe(places or "Nothing planned")):
                row.cell(text)
            if d.activities:
                row.cell(
                    "Directions",
                    link=directions_url(plan, i),
                    style=FontFace(color=INDIGO, emphasis="UNDERLINE"),
                )
            else:
                row.cell("")

    if plan.budget:
        b = plan.budget
        section("Cost breakdown")
        with pdf.table(
            col_widths=(40, 40, 40, 40, 40), headings_style=HEAD, line_height=6, text_align="LEFT"
        ) as t:
            t.row(["Travel", "Hotel", "Activities", "Food", "Total"])
            t.row([rs(b.flights_inr), rs(b.hotel_inr), rs(b.activities_inr), rs(b.food_inr), rs(b.total_inr)])

    if plan.review and not plan.review.passed and plan.review.reason:
        pdf.ln(2)
        pdf.set_font("Helvetica", "I", 9)
        pdf.multi_cell(0, 5, safe(f"Note: {plan.review.reason}"), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*GREY)
    pdf.cell(0, 5, "Made by Trip Planner (AI agents). Prices and places are sample data.")
    return bytes(pdf.output())
