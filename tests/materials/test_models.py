from __future__ import annotations

from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commentmate.db.models import Base, ImportBatch, Review, ReviewMaterial


def test_material_is_separate_from_published_reviews() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        batch = ImportBatch(
            id="batch-1",
            source_platform="meituan",
            source_reference_hash="source-hash",
            source_hotel="来源酒店",
            parsed_count=1,
            accepted_count=1,
            inserted_count=1,
            exact_duplicate_count=0,
            near_duplicate_count=0,
            rejected_count=0,
            rejection_counts={},
            result="completed",
        )
        db.add(batch)
        db.add(
            ReviewMaterial(
                id="mat-1",
                body="房间干净整洁，前台服务热情，整体入住过程很顺利。",
                source_platform="meituan",
                source_hotel="来源酒店",
                exact_fingerprint="fingerprint-1",
                similarity_fingerprint="similarity-1",
                status="pending_rewrite",
                import_batch_id=batch.id,
            )
        )
        db.commit()

        assert db.scalar(select(func.count()).select_from(ReviewMaterial)) == 1
        assert db.scalar(select(func.count()).select_from(Review)) == 0


def test_material_exact_fingerprint_is_unique() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        batch = ImportBatch(
            id="batch-1",
            source_platform="trip",
            source_reference_hash="source-hash",
            source_hotel="来源酒店",
            parsed_count=2,
            accepted_count=2,
            inserted_count=1,
            exact_duplicate_count=1,
            near_duplicate_count=0,
            rejected_count=0,
            rejection_counts={},
            result="completed",
        )
        db.add(batch)
        for material_id in ("mat-1", "mat-2"):
            db.add(
                ReviewMaterial(
                    id=material_id,
                    body=f"有效酒店评价正文 {material_id}",
                    source_platform="trip",
                    source_hotel="来源酒店",
                    exact_fingerprint="same-fingerprint",
                    similarity_fingerprint=material_id,
                    status="pending_rewrite",
                    import_batch_id=batch.id,
                )
            )

        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        else:
            raise AssertionError("duplicate exact fingerprint must fail")


def test_review_copy_event_schema_is_store_scoped_and_idempotent() -> None:
    event_table = Base.metadata.tables["review_copy_events"]

    assert {"id", "store_id", "review_id", "visit_id", "copied_at"} == set(
        event_table.columns.keys()
    )
    assert {"visit_id", "review_id"} in [
        {column.name for column in constraint.columns}
        for constraint in event_table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
    ]
    assert "created_at" in Base.metadata.tables["reviews"].columns
