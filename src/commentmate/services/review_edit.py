"""Store-scoped JSONL editing for formal reviews."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from commentmate.db.models import Review, Store


@dataclass(frozen=True)
class ReviewExportReport:
    store_id: str
    output: str
    exported_count: int


@dataclass(frozen=True)
class ReviewImportReport:
    store_id: str
    input_count: int
    changed_count: int
    unchanged_count: int
    dry_run: bool


@dataclass(frozen=True)
class ReviewEditRow:
    review_id: str
    original_body: str
    edited_body: str
    original_hash: str


REVIEW_EDIT_FIELDS = {
    "review_id",
    "original_body",
    "edited_body",
    "original_hash",
}
MIN_REVIEW_BODY_LENGTH = 20


class ReviewEditService:
    def __init__(self, database_url: str) -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(database_url, connect_args=connect_args)

    def export_reviews(self, store_id: str, output: Path) -> ReviewExportReport:
        if output.exists():
            raise FileExistsError(output)
        with Session(self.engine) as db:
            if db.get(Store, store_id) is None:
                raise ValueError("store not found")
            reviews = list(
                db.scalars(
                    select(Review)
                    .where(
                        Review.store_id == store_id,
                        Review.fallback.is_(False),
                    )
                    .order_by(Review.id)
                )
            )
        if not reviews:
            raise ValueError("store has no formal reviews")

        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_name(f".{output.name}.{secrets.token_hex(6)}.tmp")
        try:
            with temp.open("x", encoding="utf-8") as stream:
                for review in reviews:
                    body_hash = hashlib.sha256(review.body.encode("utf-8")).hexdigest()
                    stream.write(
                        json.dumps(
                            {
                                "review_id": review.id,
                                "original_body": review.body,
                                "edited_body": review.body,
                                "original_hash": body_hash,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                stream.flush()
                os.fsync(stream.fileno())
            if output.exists():
                raise FileExistsError(output)
            os.replace(temp, output)
        finally:
            if temp.exists():
                temp.unlink()

        return ReviewExportReport(
            store_id=store_id,
            output=str(output),
            exported_count=len(reviews),
        )

    def import_reviews(
        self, store_id: str, input_path: Path, *, dry_run: bool = False
    ) -> ReviewImportReport:
        rows = self._parse_rows(input_path)
        review_ids = [row.review_id for row in rows]
        if len(review_ids) != len(set(review_ids)):
            raise ValueError("duplicate review_id in input file")

        with Session(self.engine) as db:
            if db.get(Store, store_id) is None:
                raise ValueError("store not found")
            reviews = list(
                db.scalars(
                    select(Review)
                    .where(Review.id.in_(review_ids))
                    .order_by(Review.id)
                    .with_for_update()
                )
            )
            by_id = {review.id: review for review in reviews}
            changed: list[tuple[Review, str]] = []
            for index, row in enumerate(rows, start=1):
                review = by_id.get(row.review_id)
                if review is None:
                    raise ValueError(f"line {index}: review not found")
                if review.store_id != store_id or review.fallback:
                    raise ValueError(f"line {index}: review does not belong to store")
                if review.body != row.original_body:
                    raise ValueError(f"line {index}: stored review body has changed")
                if row.edited_body != row.original_body:
                    if len(row.edited_body) < MIN_REVIEW_BODY_LENGTH:
                        raise ValueError(
                            f"line {index}: edited_body must be at least "
                            f"{MIN_REVIEW_BODY_LENGTH} characters"
                        )
                    changed.append((review, row.edited_body))

            if not dry_run:
                for review, edited_body in changed:
                    review.body = edited_body
                db.commit()

        return ReviewImportReport(
            store_id=store_id,
            input_count=len(rows),
            changed_count=len(changed),
            unchanged_count=len(rows) - len(changed),
            dry_run=dry_run,
        )

    @staticmethod
    def _parse_rows(input_path: Path) -> list[ReviewEditRow]:
        lines = input_path.read_text(encoding="utf-8").splitlines()
        if not lines:
            raise ValueError("input file is empty")
        rows: list[ReviewEditRow] = []
        for index, line in enumerate(lines, start=1):
            try:
                payload: Any = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {index}: invalid JSON") from exc
            if not isinstance(payload, dict) or set(payload) != REVIEW_EDIT_FIELDS:
                raise ValueError(f"line {index}: unexpected JSONL fields")
            if not all(isinstance(payload[field], str) for field in REVIEW_EDIT_FIELDS):
                raise ValueError(f"line {index}: all fields must be strings")
            row = ReviewEditRow(
                review_id=payload["review_id"],
                original_body=payload["original_body"],
                edited_body=payload["edited_body"].strip(),
                original_hash=payload["original_hash"],
            )
            expected_hash = hashlib.sha256(row.original_body.encode("utf-8")).hexdigest()
            if row.original_hash != expected_hash:
                raise ValueError(f"line {index}: original_hash does not match original_body")
            rows.append(row)
        return rows
