"""Trip.com source adapter with a fixed business limit."""

from __future__ import annotations

from dataclasses import dataclass

from commentmate.utils.trip_reviews import parse_trip_reviews

TRIP_MATERIAL_LIMIT = 10


@dataclass(frozen=True)
class TripMaterialResult:
    hotel_name: str
    candidates: list[str]


def parse_trip_materials(page_html: str) -> TripMaterialResult:
    reviews = parse_trip_reviews(page_html, max_reviews=TRIP_MATERIAL_LIMIT)
    return TripMaterialResult(
        hotel_name=reviews[0].hotel_name,
        candidates=[review.content for review in reviews],
    )
