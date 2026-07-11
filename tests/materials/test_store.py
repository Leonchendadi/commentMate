from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from commentmate.db.models import Base, ImportBatch, ReviewMaterial
from commentmate.materials.store import MaterialStore


@pytest.fixture
def material_store(tmp_path: Path) -> MaterialStore:
    database_url = f"sqlite:///{tmp_path / 'materials.db'}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    return MaterialStore(database_url)


CANDIDATES = [
    "房间干净整洁，床品舒适，前台办理入住很快，夜间休息也安静。",
    "酒店位置靠近地铁站，周边吃饭方便，晚上房间安静，床品也很舒适。",
]


def test_preview_does_not_write(material_store: MaterialStore) -> None:
    report = material_store.preview(CANDIDATES)

    assert report.accepted_count == 2
    with Session(material_store.engine) as db:
        assert db.scalar(select(func.count()).select_from(ReviewMaterial)) == 0
        assert db.scalar(select(func.count()).select_from(ImportBatch)) == 0


def test_import_is_idempotent_and_stats_are_grouped(material_store: MaterialStore) -> None:
    first = material_store.import_candidates(
        CANDIDATES,
        source_platform="meituan",
        source_hotel="来源酒店",
        source_reference="/private/input.md",
    )
    second = material_store.import_candidates(
        CANDIDATES,
        source_platform="meituan",
        source_hotel="来源酒店",
        source_reference="/private/input.md",
    )

    assert first.inserted_count == 2
    assert second.inserted_count == 0
    assert second.exact_duplicate_count == 2
    assert second.rejection_counts == {"exact_duplicate": 2}
    assert material_store.stats() == {
        "total": 2,
        "by_platform": {"meituan": 2},
        "by_status": {"pending_rewrite": 2},
    }


def test_export_is_atomic_and_updates_material_status(
    material_store: MaterialStore, tmp_path: Path
) -> None:
    material_store.import_candidates(
        CANDIDATES,
        source_platform="trip",
        source_hotel="来源酒店",
        source_reference="https://www.trip.com/hotel/example?secret=query",
    )
    output = tmp_path / "materials.jsonl"

    exported = material_store.export_pending(output, limit=1)

    assert exported == 1
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert set(rows[0]) == {
        "material_id",
        "source_platform",
        "source_hotel",
        "source_text",
    }
    with Session(material_store.engine) as db:
        statuses = list(db.scalars(select(ReviewMaterial.status).order_by(ReviewMaterial.id)))
    assert sorted(statuses) == ["exported", "pending_rewrite"]

    with pytest.raises(FileExistsError):
        material_store.export_pending(output, limit=1)


def test_export_status_can_be_recovered_from_existing_file(
    material_store: MaterialStore, tmp_path: Path
) -> None:
    material_store.import_candidates(
        CANDIDATES,
        source_platform="meituan",
        source_hotel="来源酒店",
        source_reference="input.md",
    )
    output = tmp_path / "recovery.jsonl"
    with Session(material_store.engine) as db:
        material = db.scalar(select(ReviewMaterial).order_by(ReviewMaterial.id))
        assert material is not None
        output.write_text(
            json.dumps(
                {
                    "material_id": material.id,
                    "source_platform": material.source_platform,
                    "source_hotel": material.source_hotel,
                    "source_text": material.body,
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    assert material_store.recover_export(output) == 1
    assert material_store.recover_export(output) == 0
