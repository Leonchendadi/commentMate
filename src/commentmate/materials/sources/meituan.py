"""High-confidence parser for Meituan App Markdown exports."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

DATE_RE = re.compile(r"^\d{1,2}月\d{1,2}日$")
STAY_RE = re.compile(r"^\d{4}/\d{2}入住$")
REVIEW_TYPE_MARKERS = {"消费后评价", "来自大众点评"}
TRAVEL_MARKERS = {"情侣出游", "独自出行", "商务出差", "家庭出游", "朋友出游"}


@dataclass(frozen=True)
class MeituanParseResult:
    candidates: list[str]
    rejection_counts: dict[str, int]


def parse_meituan_markdown(markdown: str) -> MeituanParseResult:
    lines = [line.strip() for line in markdown.splitlines() if line.strip()]
    candidates: list[str] = []
    rejection_counts: Counter[str] = Counter()
    index = 0

    while index < len(lines):
        if not DATE_RE.fullmatch(lines[index]):
            index += 1
            continue

        body_start = _body_start(lines, index + 1)
        if body_start is None:
            index += 1
            continue
        body_end = _body_end(lines, body_start)
        body = " ".join(lines[body_start:body_end]).strip()
        if (
            body
            and body_end < len(lines)
            and lines[body_end].startswith(("TA赞了：", "商家回应："))
        ):
            candidates.append(body)
        else:
            rejection_counts["low_confidence_boundary"] += 1
        index = max(body_end + 1, index + 1)

    if not candidates and not rejection_counts and markdown.strip():
        rejection_counts["low_confidence_boundary"] += 1
    return MeituanParseResult(candidates, dict(rejection_counts))


def _body_start(lines: list[str], start: int) -> int | None:
    index = start
    saw_review_type = False
    while index < len(lines):
        line = lines[index]
        if line in REVIEW_TYPE_MARKERS:
            saw_review_type = True
            index += 1
            continue
        if STAY_RE.fullmatch(line) or line in TRAVEL_MARKERS:
            index += 1
            continue
        if line.startswith(("TA赞了：", "商家回应：")) or DATE_RE.fullmatch(line):
            return None
        return index if saw_review_type else None
    return None


def _body_end(lines: list[str], start: int) -> int:
    index = start
    while index < len(lines):
        if lines[index].startswith(("TA赞了：", "商家回应：")):
            return index
        index += 1
    return index
