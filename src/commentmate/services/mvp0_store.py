"""Small JSON-backed store for the MVP0 dev environment."""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any

from commentmate.core.mvp0 import (
    DEFAULT_STORE_ID,
    REVIEW_TEMPLATES,
    SELLING_POINTS,
    choose_candidates,
    selling_point_names,
    utc_now_iso,
)


@dataclass
class QrRecord:
    id: str
    store_id: str
    selling_point_ids: list[str]
    created_at: str
    active: bool = True
    visit_count: int = 0


@dataclass
class VisitRecord:
    id: str
    qr_id: str
    created_at: str
    candidate_ids: list[str]
    copied_review_id: str | None = None
    copied_at: str | None = None


@dataclass
class Mvp0State:
    qrcodes: dict[str, QrRecord] = field(default_factory=dict)
    visits: dict[str, VisitRecord] = field(default_factory=dict)


class Mvp0Store:
    def __init__(self, path: Path | None = None) -> None:
        default_path = Path(os.environ.get("COMMENTMATE_STATE_PATH", ".data/dev-state.json"))
        self._path = path or default_path
        self._lock = Lock()
        self._state = self._load()

    def current_store(self) -> dict[str, Any]:
        return {
            "id": DEFAULT_STORE_ID,
            "name": "南宁万景商务酒店",
            "status": "enabled",
            "sellingPoints": [asdict(point) for point in SELLING_POINTS],
            "defaultSellingPointIds": [
                point.id for point in SELLING_POINTS if point.default_selected
            ],
        }

    def create_qrcode(self, selling_point_ids: list[str]) -> QrRecord:
        cleaned_ids = self._clean_selling_points(selling_point_ids)
        with self._lock:
            record = QrRecord(
                id=secrets.token_urlsafe(8),
                store_id=DEFAULT_STORE_ID,
                selling_point_ids=cleaned_ids,
                created_at=utc_now_iso(),
            )
            self._state.qrcodes[record.id] = record
            self._save()
            return record

    def get_qrcode(self, qr_id: str) -> QrRecord | None:
        return self._state.qrcodes.get(qr_id)

    def create_visit(self, qr_id: str) -> VisitRecord | None:
        with self._lock:
            qr_record = self._state.qrcodes.get(qr_id)
            if qr_record is None or not qr_record.active:
                return None
            candidates = choose_candidates(qr_record.selling_point_ids, qr_record.visit_count)
            qr_record.visit_count += 1
            visit = VisitRecord(
                id=secrets.token_urlsafe(10),
                qr_id=qr_id,
                created_at=utc_now_iso(),
                candidate_ids=[review.id for review in candidates],
            )
            self._state.visits[visit.id] = visit
            self._save()
            return visit

    def get_visit(self, visit_id: str) -> VisitRecord | None:
        return self._state.visits.get(visit_id)

    def mark_copied(self, visit_id: str, review_id: str) -> VisitRecord | None:
        with self._lock:
            visit = self._state.visits.get(visit_id)
            if visit is None or review_id not in visit.candidate_ids:
                return None
            visit.copied_review_id = review_id
            visit.copied_at = utc_now_iso()
            self._save()
            return visit

    def review_payloads(self, review_ids: list[str]) -> list[dict[str, Any]]:
        reviews_by_id = {review.id: review for review in REVIEW_TEMPLATES}
        payloads: list[dict[str, Any]] = []
        for review_id in review_ids:
            review = reviews_by_id.get(review_id)
            if review is None:
                continue
            payloads.append(
                {
                    "id": review.id,
                    "body": review.body,
                    "tone": review.tone,
                    "sellingPointIds": list(review.selling_point_ids),
                    "sellingPointNames": selling_point_names(list(review.selling_point_ids)),
                    "fallback": review.fallback,
                }
            )
        return payloads

    def summary(self) -> dict[str, Any]:
        visits = list(self._state.visits.values())
        copies = [visit for visit in visits if visit.copied_review_id is not None]
        qrcodes = list(self._state.qrcodes.values())
        review_copy_counts: dict[str, int] = {}
        point_combo_counts: dict[str, int] = {}
        fallback_copy_count = 0
        fallback_ids = {review.id for review in REVIEW_TEMPLATES if review.fallback}

        for qr_record in qrcodes:
            key = "、".join(selling_point_names(qr_record.selling_point_ids))
            point_combo_counts[key] = point_combo_counts.get(key, 0) + 1
        for visit in copies:
            if visit.copied_review_id is None:
                continue
            review_copy_counts[visit.copied_review_id] = (
                review_copy_counts.get(visit.copied_review_id, 0) + 1
            )
            if visit.copied_review_id in fallback_ids:
                fallback_copy_count += 1

        return {
            "qrcodeCount": len(qrcodes),
            "scanCount": len(visits),
            "copyCount": len(copies),
            "copyRate": round(len(copies) / len(visits), 4) if visits else 0,
            "reviewCopyCounts": review_copy_counts,
            "sellingPointComboCounts": point_combo_counts,
            "fallbackCopyCount": fallback_copy_count,
            "storeReviewCount": len(
                [r for r in REVIEW_TEMPLATES if r.store_id == DEFAULT_STORE_ID]
            ),
            "fallbackReviewCount": len([r for r in REVIEW_TEMPLATES if r.fallback]),
        }

    def reset(self) -> None:
        with self._lock:
            self._state = Mvp0State()
            self._save()

    def _clean_selling_points(self, selling_point_ids: list[str]) -> list[str]:
        valid_ids = {point.id for point in SELLING_POINTS}
        cleaned = [point_id for point_id in selling_point_ids if point_id in valid_ids]
        if cleaned:
            return list(dict.fromkeys(cleaned))
        return [point.id for point in SELLING_POINTS if point.default_selected]

    def _load(self) -> Mvp0State:
        if not self._path.exists():
            return Mvp0State()
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        return Mvp0State(
            qrcodes={
                key: QrRecord(**value) for key, value in raw.get("qrcodes", {}).items()
            },
            visits={key: VisitRecord(**value) for key, value in raw.get("visits", {}).items()},
        )

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "qrcodes": {key: asdict(value) for key, value in self._state.qrcodes.items()},
            "visits": {key: asdict(value) for key, value in self._state.visits.items()},
        }
        self._path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
