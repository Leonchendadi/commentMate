from __future__ import annotations

import hashlib
import json
import os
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


def _write_jsonl(path: Path, rows: list[dict[str, str]]) -> None:
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def _review_bodies(database_url: str) -> dict[str, str]:
    engine = create_engine(database_url)
    with Session(engine) as db:
        return {review.id: review.body for review in db.scalars(select(Review))}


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


def test_export_reviews_does_not_overwrite_file_created_during_export(
    monkeypatch: object, tmp_path: Path
) -> None:
    service = ReviewEditService(_database_url(tmp_path))
    output = tmp_path / "raced.jsonl"
    original_link = os.link

    def create_competing_file_then_link(source: Path, destination: Path) -> None:
        destination.write_text("created by another process", encoding="utf-8")
        original_link(source, destination)

    monkeypatch.setattr("commentmate.services.review_edit.os.link", create_competing_file_then_link)

    with pytest.raises(FileExistsError):
        service.export_reviews("ruihao-international", output)

    assert output.read_text(encoding="utf-8") == "created by another process"


@pytest.mark.parametrize("store_id", ["missing-store", "empty-store"])
def test_export_reviews_rejects_missing_or_empty_store(tmp_path: Path, store_id: str) -> None:
    service = ReviewEditService(_database_url(tmp_path))
    output = tmp_path / f"{store_id}.jsonl"

    with pytest.raises(ValueError):
        service.export_reviews(store_id, output)

    assert not output.exists()


def test_import_reviews_dry_run_reports_without_writing(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    service = ReviewEditService(database_url)
    input_path = tmp_path / "dry-run.jsonl"
    service.export_reviews("ruihao-international", input_path)
    rows = _read_jsonl(input_path)
    rows[0]["edited_body"] = "房间整体住下来还不错，前台办理入住速度快，工作人员沟通也很顺畅。"
    _write_jsonl(input_path, rows)
    before = _review_bodies(database_url)

    report = service.import_reviews("ruihao-international", input_path, dry_run=True)

    assert report.store_id == "ruihao-international"
    assert report.input_count == 2
    assert report.changed_count == 1
    assert report.unchanged_count == 1
    assert report.dry_run is True
    assert _review_bodies(database_url) == before


def test_import_reviews_updates_all_changed_rows_atomically(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    service = ReviewEditService(database_url)
    input_path = tmp_path / "import.jsonl"
    service.export_reviews("ruihao-international", input_path)
    rows = _read_jsonl(input_path)
    rows[0]["edited_body"] = "房间整体体验不错，入住办理速度比较快，前台工作人员沟通顺畅。"
    rows[1]["edited_body"] = "晚上休息比较安静，房间收拾得整洁，整个入住过程也比较顺利。"
    _write_jsonl(input_path, rows)

    report = service.import_reviews("ruihao-international", input_path)

    assert report.changed_count == 2
    assert report.unchanged_count == 0
    assert report.dry_run is False
    bodies = _review_bodies(database_url)
    assert bodies["review-a"] == rows[0]["edited_body"]
    assert bodies["review-b"] == rows[1]["edited_body"]
    assert bodies["other-review"].startswith("其他门店")


@pytest.mark.parametrize(
    ("content", "error"),
    [
        ("", "empty"),
        ("not-json\n", "line 1"),
        (json.dumps({"review_id": "review-a"}) + "\n", "fields"),
    ],
)
def test_import_reviews_rejects_invalid_jsonl(
    tmp_path: Path, content: str, error: str
) -> None:
    service = ReviewEditService(_database_url(tmp_path))
    input_path = tmp_path / "invalid.jsonl"
    input_path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match=error):
        service.import_reviews("ruihao-international", input_path, dry_run=True)


def test_import_reviews_rejects_duplicate_ids(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    service = ReviewEditService(database_url)
    input_path = tmp_path / "duplicate.jsonl"
    service.export_reviews("ruihao-international", input_path)
    rows = _read_jsonl(input_path)
    _write_jsonl(input_path, [rows[0], rows[0]])

    with pytest.raises(ValueError, match="duplicate review_id"):
        service.import_reviews("ruihao-international", input_path, dry_run=True)


@pytest.mark.parametrize("case", ["hash", "stale", "missing", "cross-store", "fallback"])
def test_import_reviews_rejects_identity_and_conflict_errors(tmp_path: Path, case: str) -> None:
    database_url = _database_url(tmp_path)
    service = ReviewEditService(database_url)
    input_path = tmp_path / f"{case}.jsonl"
    service.export_reviews("ruihao-international", input_path)
    rows = _read_jsonl(input_path)
    if case == "hash":
        rows[0]["original_hash"] = "0" * 64
    elif case == "stale":
        engine = create_engine(database_url)
        with Session(engine) as db:
            review = db.get(Review, rows[0]["review_id"])
            assert review is not None
            review.body = "数据库中的正文已经由另一名操作员修改，旧文件不能覆盖这次新修改。"
            db.commit()
    elif case == "missing":
        rows[0]["review_id"] = "missing-review"
    elif case == "cross-store":
        rows[0]["review_id"] = "other-review"
    else:
        rows[0]["review_id"] = "fallback-review"
    _write_jsonl(input_path, rows)

    with pytest.raises(ValueError):
        service.import_reviews("ruihao-international", input_path, dry_run=True)


def test_import_reviews_validates_only_changed_body_length(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    engine = create_engine(database_url)
    with Session(engine) as db:
        legacy = db.get(Review, "review-b")
        assert legacy is not None
        legacy.body = "旧短评"
        db.commit()
    service = ReviewEditService(database_url)
    input_path = tmp_path / "length.jsonl"
    service.export_reviews("ruihao-international", input_path)
    rows = _read_jsonl(input_path)
    rows[0]["edited_body"] = "太短"
    _write_jsonl(input_path, rows)

    with pytest.raises(ValueError, match="at least 20"):
        service.import_reviews("ruihao-international", input_path, dry_run=True)

    rows[0]["edited_body"] = "这条修改后的评论长度足够，可以通过新的正文长度校验并正常导入。"
    _write_jsonl(input_path, rows)
    report = service.import_reviews("ruihao-international", input_path, dry_run=True)
    assert report.changed_count == 1
    assert report.unchanged_count == 1


def test_import_reviews_rolls_back_when_any_row_is_invalid(tmp_path: Path) -> None:
    database_url = _database_url(tmp_path)
    service = ReviewEditService(database_url)
    input_path = tmp_path / "rollback.jsonl"
    service.export_reviews("ruihao-international", input_path)
    rows = _read_jsonl(input_path)
    rows[0]["edited_body"] = "第一条评论已经修改为合规长度，但第二条无效时也不能单独写入数据库。"
    rows[1]["edited_body"] = "太短"
    _write_jsonl(input_path, rows)
    before = _review_bodies(database_url)

    with pytest.raises(ValueError, match="at least 20"):
        service.import_reviews("ruihao-international", input_path)

    assert _review_bodies(database_url) == before
