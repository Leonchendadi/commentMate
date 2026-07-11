"""Fetch and parse public Trip.com hotel review snippets."""

from __future__ import annotations

import csv
import html
import json
import random
import re
import sys
import time
from dataclasses import asdict, dataclass
from json import JSONDecoder
from typing import Any, Literal, TextIO

import httpx

DEFAULT_HEADERS = {
    "accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,"
        "image/apng,*/*;q=0.8"
    ),
    "accept-language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
    "cache-control": "no-cache",
    "pragma": "no-cache",
    "sec-ch-ua": '"Not/A)Brand";v="8", "Chromium";v="126", "Google Chrome";v="126"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Linux"',
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
}

BLOCK_MARKERS = (
    "complete the captcha",
    "captcha verification",
    "verify you are human",
    "access denied",
    "are you a robot",
    "not a robot",
    "unusual traffic",
    "security check",
)

OutputFormat = Literal["json", "csv"]


@dataclass(frozen=True)
class HotelReview:
    """The only fields this scraper is allowed to persist."""

    hotel_name: str
    content: str


class TripReviewFetchError(RuntimeError):
    """Raised when Trip.com blocks or changes the expected page shape."""


def fetch_trip_reviews(
    url: str,
    *,
    max_reviews: int = 20,
    delay_seconds: float = 1.5,
    timeout_seconds: float = 20.0,
    retries: int = 2,
) -> list[HotelReview]:
    """Fetch a Trip.com hotel page and return hotel name plus review content only."""

    page_html = _fetch_page(
        url,
        delay_seconds=delay_seconds,
        timeout_seconds=timeout_seconds,
        retries=retries,
    )
    return parse_trip_reviews(page_html, max_reviews=max_reviews)


def parse_trip_reviews(page_html: str, *, max_reviews: int = 20) -> list[HotelReview]:
    """Parse Trip.com's embedded Next.js payload without storing user or time data."""

    if max_reviews < 1:
        raise ValueError("max_reviews must be at least 1")

    payload = _extract_next_payload(page_html)
    hotel_name = _extract_hotel_name(payload) or _extract_hotel_name_from_html(page_html)
    contents = _extract_review_contents(payload)

    if not contents:
        contents = _extract_visible_review_text(page_html)

    if not hotel_name:
        raise TripReviewFetchError("Could not find the hotel name in the Trip.com page.")
    if not contents:
        raise TripReviewFetchError(
            "Could not find review content. The page may be blocked or Trip.com changed its data."
        )

    return [
        HotelReview(hotel_name=hotel_name, content=content) for content in contents[:max_reviews]
    ]


def write_reviews(
    reviews: list[HotelReview],
    *,
    output_format: OutputFormat,
    stream: TextIO = sys.stdout,
) -> None:
    """Write reviews as JSON or CSV with no reviewer or timestamp columns."""

    if output_format == "json":
        json.dump([asdict(review) for review in reviews], stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        return

    writer = csv.DictWriter(stream, fieldnames=["hotel_name", "content"])
    writer.writeheader()
    for review in reviews:
        writer.writerow(asdict(review))


def _fetch_page(
    url: str,
    *,
    delay_seconds: float,
    timeout_seconds: float,
    retries: int,
) -> str:
    if delay_seconds < 0:
        raise ValueError("delay_seconds cannot be negative")
    if retries < 0:
        raise ValueError("retries cannot be negative")

    last_error: Exception | None = None
    with httpx.Client(
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
        timeout=timeout_seconds,
        trust_env=False,
    ) as client:
        for attempt in range(retries + 1):
            if attempt > 0:
                time.sleep(delay_seconds + random.uniform(0, max(0.2, delay_seconds / 2)))

            try:
                response = client.get(url)
                if response.status_code in {403, 429}:
                    raise TripReviewFetchError(
                        f"Trip.com returned HTTP {response.status_code}; "
                        "likely anti-bot throttling."
                    )
                response.raise_for_status()
                _raise_if_blocked(response.text)
                return response.text
            except (httpx.HTTPError, TripReviewFetchError) as exc:
                last_error = exc

    raise TripReviewFetchError(f"Failed to fetch Trip.com page: {last_error}") from last_error


def _raise_if_blocked(page_html: str) -> None:
    lower_html = page_html.lower()
    if any(marker in lower_html for marker in BLOCK_MARKERS):
        raise TripReviewFetchError(
            "Trip.com appears to have returned an anti-bot or verification page."
        )


def _extract_next_payload(page_html: str) -> str:
    chunks: list[str] = []
    pattern = r"<script[^>]*>\s*self\.__next_f\.push\((.*?)\)\s*</script>"
    for match in re.finditer(pattern, page_html, re.S):
        try:
            pushed_items = json.loads(match.group(1))
        except json.JSONDecodeError:
            continue

        if isinstance(pushed_items, list):
            chunks.extend(item for item in pushed_items if isinstance(item, str))

    return "".join(chunks)


def _extract_hotel_name(payload: str) -> str | None:
    for detail_response in _json_values_after_key(payload, "hotelDetailResponse"):
        if not isinstance(detail_response, dict):
            continue

        hotel_base_info = detail_response.get("hotelBaseInfo")
        if not isinstance(hotel_base_info, dict):
            continue

        name_info = hotel_base_info.get("nameInfo")
        if isinstance(name_info, dict):
            for key in ("nameLocale", "name", "nameEn"):
                name = _clean_text(name_info.get(key))
                if name:
                    return name

        hotel_names = hotel_base_info.get("hotelNames")
        if isinstance(hotel_names, list):
            for name in hotel_names:
                clean_name = _clean_text(name)
                if clean_name:
                    return clean_name

    for name_info in _json_values_after_key(payload, "nameInfo"):
        if not isinstance(name_info, dict):
            continue

        for key in ("nameLocale", "name", "nameEn"):
            name = _clean_text(name_info.get(key))
            if name:
                return name

    return None


def _extract_hotel_name_from_html(page_html: str) -> str | None:
    match = re.search(r"<title>(.*?)</title>", page_html, re.S | re.I)
    if not match:
        return None

    title = _clean_text(match.group(1))
    if not title:
        return None

    return title.split(" - ", maxsplit=1)[0]


def _extract_review_contents(payload: str) -> list[str]:
    contents: list[str] = []
    seen: set[str] = set()

    for comment_list in _json_values_after_key(payload, "commentList"):
        if not isinstance(comment_list, list):
            continue

        for item in comment_list:
            if not isinstance(item, dict):
                continue

            content = _clean_text(item.get("content"))
            if not content or content in seen:
                continue

            seen.add(content)
            contents.append(content)

    return contents


def _extract_visible_review_text(page_html: str) -> list[str]:
    contents: list[str] = []
    seen: set[str] = set()
    pattern = re.compile(
        r"<[^>]+(?=[^>]*commentTextPrimary)(?=[^>]*aria-label=\"([^\"]+)\")[^>]*>",
        re.I | re.S,
    )

    for match in pattern.finditer(page_html):
        content = _clean_text(match.group(1))
        if not content or content in seen:
            continue

        seen.add(content)
        contents.append(content)

    return contents


def _json_values_after_key(payload: str, key: str) -> list[Any]:
    decoder = JSONDecoder()
    key_pattern = re.compile(rf'"{re.escape(key)}"\s*:')
    values: list[Any] = []
    position = 0

    while True:
        match = key_pattern.search(payload, position)
        if not match:
            return values

        value_start = match.end()
        while value_start < len(payload) and payload[value_start].isspace():
            value_start += 1
        try:
            value, value_end = decoder.raw_decode(payload[value_start:])
        except json.JSONDecodeError:
            position = value_start
            continue

        values.append(value)
        position = value_start + value_end


def _clean_text(value: object) -> str:
    if not isinstance(value, str):
        return ""

    without_tags = re.sub(r"<[^>]+>", " ", value)
    decoded = html.unescape(without_tags)
    return re.sub(r"\s+", " ", decoded).strip()
