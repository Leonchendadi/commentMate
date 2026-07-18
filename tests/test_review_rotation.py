from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from commentmate.core.mvp0 import DEFAULT_STORE_ID
from commentmate.db.models import Review, ReviewCopyEvent, Store
from commentmate.services.mvp0_store import Mvp0Store


@pytest.fixture
def review_store(tmp_path: Path) -> Mvp0Store:
    return Mvp0Store(f"sqlite:///{tmp_path / 'rotation.db'}")


def replace_reviews(
    store: Mvp0Store,
    review_ids: list[str],
    *,
    fallback: bool = False,
    selling_points: list[str] | None = None,
    disable_existing: bool = True,
) -> None:
    created_at = datetime(2026, 7, 18, tzinfo=UTC)
    with Session(store.engine) as db:
        if disable_existing:
            db.execute(update(Review).values(enabled=False))
        for index, review_id in enumerate(review_ids):
            db.add(
                Review(
                    id=review_id,
                    store_id=None if fallback else DEFAULT_STORE_ID,
                    selling_point_ids=selling_points or ["clean"],
                    body=f"评价 {review_id}",
                    tone="自然",
                    enabled=True,
                    fallback=fallback,
                    created_at=created_at + timedelta(seconds=index),
                )
            )
        db.commit()


def candidate_ids(store: Mvp0Store, qr_id: str) -> list[str]:
    visit = store.create_visit(qr_id)
    assert visit is not None
    return visit.candidate_ids


def test_store_reviews_remain_ahead_of_older_fallbacks(review_store: Mvp0Store) -> None:
    replace_reviews(
        review_store,
        ["fallback-a", "fallback-b", "fallback-c"],
        fallback=True,
    )
    replace_reviews(
        review_store,
        ["store-a", "store-b", "store-c", "store-d"],
        disable_existing=False,
    )
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])

    assert candidate_ids(review_store, qr.id) == ["store-a", "store-b", "store-c"]
    first = review_store.create_visit(qr.id)
    assert first is not None
    review_store.mark_copied(first.id, "store-a")

    assert candidate_ids(review_store, qr.id) == ["store-b", "store-c", "store-d"]


def test_fallbacks_only_fill_missing_store_candidates(review_store: Mvp0Store) -> None:
    replace_reviews(
        review_store,
        ["fallback-a", "fallback-b", "fallback-c"],
        fallback=True,
    )
    replace_reviews(
        review_store,
        ["store-a", "store-b"],
        disable_existing=False,
    )
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])

    assert candidate_ids(review_store, qr.id) == ["store-a", "store-b", "fallback-a"]


def test_selling_point_combinations_share_store_queue(review_store: Mvp0Store) -> None:
    replace_reviews(
        review_store,
        ["queue-a", "queue-b", "queue-c", "queue-d"],
        selling_points=["clean", "frontdesk"],
    )
    clean_qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])
    combo_qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean", "frontdesk"])

    first = review_store.create_visit(clean_qr.id)
    assert first is not None
    assert first.candidate_ids == ["queue-a", "queue-b", "queue-c"]
    review_store.mark_copied(first.id, "queue-a")

    assert candidate_ids(review_store, combo_qr.id) == ["queue-b", "queue-c", "queue-d"]


def test_fallback_queue_is_isolated_by_store(review_store: Mvp0Store) -> None:
    replace_reviews(
        review_store,
        ["fallback-a", "fallback-b", "fallback-c", "fallback-d"],
        fallback=True,
    )
    with Session(review_store.engine) as db:
        db.add(Store(id="other-store", name="其他酒店", status="enabled"))
        db.commit()
    first_qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])
    other_qr = review_store.create_qrcode("other-store", ["clean"])

    first = review_store.create_visit(first_qr.id)
    assert first is not None
    review_store.mark_copied(first.id, "fallback-a")

    assert candidate_ids(review_store, other_qr.id) == [
        "fallback-a",
        "fallback-b",
        "fallback-c",
    ]


def test_copy_retry_is_idempotent_but_another_candidate_is_consumed(
    review_store: Mvp0Store,
) -> None:
    replace_reviews(review_store, ["queue-a", "queue-b", "queue-c", "queue-d"])
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])
    visit = review_store.create_visit(qr.id)
    assert visit is not None

    review_store.mark_copied(visit.id, "queue-a")
    review_store.mark_copied(visit.id, "queue-a")
    latest = review_store.mark_copied(visit.id, "queue-b")

    assert latest is not None
    assert latest.copied_review_id == "queue-b"
    with Session(review_store.engine) as db:
        events = list(db.scalars(select(ReviewCopyEvent).order_by(ReviewCopyEvent.id)))
    assert [event.review_id for event in events] == ["queue-a", "queue-b"]


def test_all_used_reviews_cycle_from_least_recently_used(review_store: Mvp0Store) -> None:
    replace_reviews(review_store, ["queue-a", "queue-b", "queue-c", "queue-d"])
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])

    for expected in ["queue-a", "queue-b", "queue-c", "queue-d"]:
        visit = review_store.create_visit(qr.id)
        assert visit is not None
        assert visit.candidate_ids[0] == expected
        review_store.mark_copied(visit.id, expected)

    assert candidate_ids(review_store, qr.id) == ["queue-a", "queue-b", "queue-c"]


def test_new_review_follows_existing_unused_and_precedes_used(review_store: Mvp0Store) -> None:
    replace_reviews(review_store, ["queue-a", "queue-b", "queue-c"])
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])
    first = review_store.create_visit(qr.id)
    assert first is not None
    review_store.mark_copied(first.id, "queue-a")

    with Session(review_store.engine) as db:
        db.add(
            Review(
                id="queue-new",
                store_id=DEFAULT_STORE_ID,
                selling_point_ids=["clean"],
                body="新增评价",
                tone="自然",
                enabled=True,
                fallback=False,
                created_at=datetime(2026, 7, 19, tzinfo=UTC),
            )
        )
        db.commit()

    assert candidate_ids(review_store, qr.id) == ["queue-b", "queue-c", "queue-new"]


def test_concurrent_different_copies_preserve_both_events(review_store: Mvp0Store) -> None:
    replace_reviews(review_store, ["queue-a", "queue-b", "queue-c"])
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])
    visit = review_store.create_visit(qr.id)
    assert visit is not None

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda review_id: review_store.mark_copied(visit.id, review_id),
                ["queue-a", "queue-b"],
            )
        )

    assert all(result is not None for result in results)
    with Session(review_store.engine) as db:
        event_count = db.scalar(select(func.count()).select_from(ReviewCopyEvent))
    assert event_count == 2


def test_clear_trial_events_also_clears_copy_queue(review_store: Mvp0Store) -> None:
    replace_reviews(review_store, ["queue-a", "queue-b", "queue-c"])
    qr = review_store.create_qrcode(DEFAULT_STORE_ID, ["clean"])
    visit = review_store.create_visit(qr.id)
    assert visit is not None
    review_store.mark_copied(visit.id, "queue-a")

    review_store.clear_trial_events(DEFAULT_STORE_ID)

    with Session(review_store.engine) as db:
        event_count = db.scalar(select(func.count()).select_from(ReviewCopyEvent))
    assert event_count == 0
