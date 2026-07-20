from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from commentmate.db.models import Base, Review, Store
from commentmate.services.review_edit import ReviewEditService


def _database_url(tmp_path: Path) -> str:
    database_url = f"sqlite:///{tmp_path / 'review-edit.db'}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                Store(id="ruihao-international", name="瑞豪国际酒店", status="enabled"),
                Store(id="other-store", name="其他酒店", status="enabled"),
                Store(id="empty-store", name="空门店", status="enabled"),
            ]
        )
        db.add_all(
            [
                Review(
                    id="review-b",
                    store_id="ruihao-international",
                    selling_point_ids=["quiet"],
                    body="晚上休息还算安静，房间整体收拾得比较整洁，入住过程也很顺利。",
                    tone="自然简短",
                    enabled=False,
                    fallback=False,
                ),
                Review(
                    id="review-a",
                    store_id="ruihao-international",
                    selling_point_ids=["clean"],
                    body="房间还行，但是隔音很差，前台办理入住的速度倒是比较快。",
                    tone="口语化",
                    enabled=True,
                    fallback=False,
                ),
                Review(
                    id="other-review",
                    store_id="other-store",
                    selling_point_ids=["clean"],
                    body="其他门店的评论不应该出现在瑞豪国际酒店的导出文件中。",
                    tone="自然简短",
                    enabled=True,
                    fallback=False,
                ),
                Review(
                    id="fallback-review",
                    store_id=None,
                    selling_point_ids=[],
                    body="这是一条所有门店共用的兜底评论，不属于任何门店的专属库存。",
                    tone="自然简短",
                    enabled=True,
                    fallback=True,
                ),
            ]
        )
        db.commit()
    return database_url


def _read_jsonl(path: Path) -> list[dict[str, str]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_export_reviews_is_store_scoped_stable_and_read_only(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    service = ReviewEditService(database_url)
    output = tmp_path / "ruihao.jsonl"

    report = service.export_reviews("ruihao-international", output)

    assert report.store_id == "ruihao-international"
    assert report.output == str(output)
    assert report.exported_count == 2
    rows = _read_jsonl(output)
    assert [row["review_id"] for row in rows] == ["review-a", "review-b"]
    assert set(rows[0]) == {
        "review_id",
        "original_body",
        "edited_body",
        "original_hash",
    }
    assert rows[0]["edited_body"] == rows[0]["original_body"]
    assert rows[0]["original_hash"] == hashlib.sha256(
        rows[0]["original_body"].encode("utf-8")
    ).hexdigest()

    engine = create_engine(database_url)
    with Session(engine) as db:
        reviews = list(db.scalars(select(Review).order_by(Review.id)))
    assert [review.id for review in reviews] == [
        "fallback-review",
        "other-review",
        "review-a",
        "review-b",
    ]
    assert [review.enabled for review in reviews if review.store_id == "ruihao-international"] == [
        True,
        False,
    ]


def test_export_reviews_refuses_existing_output(tmp_path: Path) -> None:
    service = ReviewEditService(_database_url(tmp_path))
    output = tmp_path / "existing.jsonl"
    output.write_text("keep me", encoding="utf-8")

    with pytest.raises(FileExistsError):
        service.export_reviews("ruihao-international", output)

    assert output.read_text(encoding="utf-8") == "keep me"


@pytest.mark.parametrize("store_id", ["missing-store", "empty-store"])
def test_export_reviews_rejects_missing_or_empty_store(tmp_path: Path, store_id: str) -> None:
    service = ReviewEditService(_database_url(tmp_path))
    output = tmp_path / f"{store_id}.jsonl"

    with pytest.raises(ValueError):
        service.export_reviews(store_id, output)

    assert not output.exists()
