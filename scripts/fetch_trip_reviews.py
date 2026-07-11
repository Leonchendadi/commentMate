#!/usr/bin/env python3
"""CLI for fetching Trip.com hotel reviews with minimal retained fields."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from commentmate.utils.trip_reviews import (
    TripReviewFetchError,
    fetch_trip_reviews,
    write_reviews,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Fetch Trip.com hotel review content; stores only hotel_name and content.",
    )
    parser.add_argument("url", help="Trip.com hotel detail URL")
    parser.add_argument("--max-reviews", type=int, default=20, help="Maximum reviews to output")
    parser.add_argument(
        "--format",
        choices=("json", "csv"),
        default="json",
        help="Output format",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Delay between retry attempts in seconds",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="HTTP timeout in seconds",
    )
    parser.add_argument("--retries", type=int, default=2, help="Retry count for transient failures")
    args = parser.parse_args()

    try:
        reviews = fetch_trip_reviews(
            args.url,
            max_reviews=args.max_reviews,
            delay_seconds=args.delay,
            timeout_seconds=args.timeout,
            retries=args.retries,
        )
    except (TripReviewFetchError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    write_reviews(reviews, output_format=args.format)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
