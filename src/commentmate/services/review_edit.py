"""Store-scoped JSONL editing for formal reviews."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from commentmate.db.models import Review, Store


@dataclass(frozen=True)
class ReviewExportReport:
    store_id: str
    output: str
    exported_count: int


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
