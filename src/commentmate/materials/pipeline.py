"""Shared privacy, quality, and deduplication pipeline."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from commentmate.materials.deduplication import (
    exact_fingerprint,
    is_near_duplicate,
    similarity_fingerprint,
)

PRIVATE_RE = re.compile(
    r"(?:1[3-9]\d{9}|(?:微信|vx|v信|手机号|电话|订单号)\s*[:：]?\s*[A-Za-z0-9_-]{5,})",
    re.I,
)
HOTEL_TERMS = ("酒店", "房间", "客房", "入住", "退房", "前台", "床品", "卫生间")
NON_HOTEL_TERMS = ("火锅", "菜品", "锅底", "上菜", "外卖", "餐厅")


@dataclass(frozen=True)
class AcceptedMaterial:
    body: str
    exact_fingerprint: str
    similarity_fingerprint: str


@dataclass(frozen=True)
class PipelineResult:
    accepted: list[AcceptedMaterial]
    rejection_counts: dict[str, int]
    exact_duplicate_count: int
    near_duplicate_count: int


def process_candidates(
    candidates: list[str], *, existing_materials: list[tuple[str, str]]
) -> PipelineResult:
    accepted: list[AcceptedMaterial] = []
    rejection_counts: Counter[str] = Counter()
    exact_duplicate_count = 0
    near_duplicate_count = 0
    known = list(existing_materials)
    known_exact = {fingerprint for _, fingerprint in known}

    for candidate in candidates:
        body = normalize_body(candidate)
        reason = _quality_rejection(body)
        if reason:
            rejection_counts[reason] += 1
            continue
        fingerprint = exact_fingerprint(body)
        if fingerprint in known_exact:
            exact_duplicate_count += 1
            continue
        if any(is_near_duplicate(body, existing_body) for existing_body, _ in known):
            near_duplicate_count += 1
            continue
        item = AcceptedMaterial(body, fingerprint, similarity_fingerprint(body))
        accepted.append(item)
        known.append((body, fingerprint))
        known_exact.add(fingerprint)

    return PipelineResult(
        accepted,
        dict(rejection_counts),
        exact_duplicate_count,
        near_duplicate_count,
    )


def normalize_body(value: str) -> str:
    normalized = unicodedata.normalize("NFC", value)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(r"([。！？,.!?])\1+", r"\1", normalized)
    return normalized


def _quality_rejection(body: str) -> str | None:
    if PRIVATE_RE.search(body):
        return "private_information"
    chinese_count = len(re.findall(r"[\u4e00-\u9fff]", body))
    if chinese_count < 20:
        return "too_short"
    if any(term in body for term in NON_HOTEL_TERMS) and not any(
        term in body for term in HOTEL_TERMS
    ):
        return "not_hotel_review"
    if not any(term in body for term in HOTEL_TERMS):
        return "not_hotel_review"
    return None
