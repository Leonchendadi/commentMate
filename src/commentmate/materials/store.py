"""Transactional persistence and export for review materials."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session

from commentmate.db.models import ImportBatch, ReviewMaterial
from commentmate.materials.pipeline import PipelineResult, process_candidates


@dataclass(frozen=True)
class MaterialReport:
    parsed_count: int
    accepted_count: int
    inserted_count: int
    exact_duplicate_count: int
    near_duplicate_count: int
    rejected_count: int
    rejection_counts: dict[str, int]
    samples: list[str]


class MaterialStore:
    def __init__(self, database_url: str) -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(database_url, connect_args=connect_args)

    def preview(self, candidates: list[str]) -> MaterialReport:
        result = self._process(candidates)
        return self._report(candidates, result, inserted_count=0)

    def import_candidates(
        self,
        candidates: list[str],
        *,
        source_platform: str,
        source_hotel: str,
        source_reference: str,
        parser_rejection_counts: dict[str, int] | None = None,
    ) -> MaterialReport:
        hotel = source_hotel.strip()
        if not hotel:
            raise ValueError("source hotel cannot be empty")
        if source_platform not in {"trip", "meituan"}:
            raise ValueError("unsupported source platform")
        result = self._process(candidates)
        parser_rejections = Counter(parser_rejection_counts or {})
        batch_id = f"batch_{secrets.token_urlsafe(12)}"
        now = datetime.now(UTC)

        with Session(self.engine) as db:
            for item in result.accepted:
                db.add(
                    ReviewMaterial(
                        id=f"mat_{secrets.token_urlsafe(12)}",
                        body=item.body,
                        source_platform=source_platform,
                        source_hotel=hotel,
                        exact_fingerprint=item.exact_fingerprint,
                        similarity_fingerprint=item.similarity_fingerprint,
                        status="pending_rewrite",
                        import_batch_id=batch_id,
                        created_at=now,
                    )
                )
            report = self._report(candidates, result, inserted_count=len(result.accepted))
            all_rejections = Counter(report.rejection_counts) + parser_rejections
            rejected_count = report.rejected_count + sum(parser_rejections.values())
            db.add(
                ImportBatch(
                    id=batch_id,
                    source_platform=source_platform,
                    source_reference_hash=hashlib.sha256(source_reference.encode()).hexdigest(),
                    source_hotel=hotel,
                    parsed_count=len(candidates) + sum(parser_rejections.values()),
                    accepted_count=report.accepted_count,
                    inserted_count=report.inserted_count,
                    exact_duplicate_count=report.exact_duplicate_count,
                    near_duplicate_count=report.near_duplicate_count,
                    rejected_count=rejected_count,
                    rejection_counts=dict(all_rejections),
                    result="completed",
                    created_at=now,
                )
            )
            db.commit()
        return MaterialReport(
            parsed_count=len(candidates) + sum(parser_rejections.values()),
            accepted_count=report.accepted_count,
            inserted_count=report.inserted_count,
            exact_duplicate_count=report.exact_duplicate_count,
            near_duplicate_count=report.near_duplicate_count,
            rejected_count=rejected_count,
            rejection_counts=dict(all_rejections),
            samples=report.samples,
        )

    def stats(self) -> dict[str, Any]:
        with Session(self.engine) as db:
            total = db.scalar(select(func.count()).select_from(ReviewMaterial)) or 0
            platform_rows = db.execute(
                select(ReviewMaterial.source_platform, func.count()).group_by(
                    ReviewMaterial.source_platform
                )
            )
            status_rows = db.execute(
                select(ReviewMaterial.status, func.count()).group_by(ReviewMaterial.status)
            )
            return {
                "total": total,
                "by_platform": self._count_rows(platform_rows.tuples()),
                "by_status": self._count_rows(status_rows.tuples()),
            }

    def export_pending(self, output: Path, *, limit: int) -> int:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if output.exists():
            raise FileExistsError(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_name(f".{output.name}.{secrets.token_hex(6)}.tmp")
        export_batch_id = f"export_{secrets.token_urlsafe(12)}"
        with Session(self.engine) as db:
            materials = list(
                db.scalars(
                    select(ReviewMaterial)
                    .where(ReviewMaterial.status == "pending_rewrite")
                    .order_by(ReviewMaterial.created_at, ReviewMaterial.id)
                    .limit(limit)
                )
            )
            try:
                with temp.open("x", encoding="utf-8") as stream:
                    for item in materials:
                        stream.write(
                            json.dumps(
                                {
                                    "material_id": item.id,
                                    "source_platform": item.source_platform,
                                    "source_hotel": item.source_hotel,
                                    "source_text": item.body,
                                },
                                ensure_ascii=False,
                            )
                            + "\n"
                        )
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, output)
                now = datetime.now(UTC)
                for item in materials:
                    item.status = "exported"
                    item.export_batch_id = export_batch_id
                    item.exported_at = now
                db.commit()
            except Exception:
                db.rollback()
                if temp.exists():
                    temp.unlink()
                raise
        return len(materials)

    def recover_export(self, output: Path) -> int:
        rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
        material_ids = [row["material_id"] for row in rows]
        if len(material_ids) != len(set(material_ids)):
            raise ValueError("duplicate material_id in export file")
        with Session(self.engine) as db:
            materials = list(
                db.scalars(select(ReviewMaterial).where(ReviewMaterial.id.in_(material_ids)))
            )
            if len(materials) != len(material_ids):
                raise ValueError("export file references unknown material")
            by_id = {item.id: item for item in materials}
            changed = 0
            now = datetime.now(UTC)
            export_batch_id = f"recovered_{hashlib.sha256(output.read_bytes()).hexdigest()[:20]}"
            for row in rows:
                item = by_id[row["material_id"]]
                if row != {
                    "material_id": item.id,
                    "source_platform": item.source_platform,
                    "source_hotel": item.source_hotel,
                    "source_text": item.body,
                }:
                    raise ValueError("export row does not match stored material")
                if item.status == "pending_rewrite":
                    item.status = "exported"
                    item.export_batch_id = export_batch_id
                    item.exported_at = now
                    changed += 1
                elif item.status != "exported":
                    raise ValueError("material is not recoverable")
            db.commit()
            return changed

    def _process(self, candidates: list[str]) -> PipelineResult:
        with Session(self.engine) as db:
            existing = list(
                db.execute(
                    select(ReviewMaterial.body, ReviewMaterial.exact_fingerprint)
                ).tuples()
            )
        return process_candidates(candidates, existing_materials=existing)

    @staticmethod
    def _report(
        candidates: list[str], result: PipelineResult, *, inserted_count: int
    ) -> MaterialReport:
        rejected_count = len(candidates) - len(result.accepted)
        rejection_counts = Counter(result.rejection_counts)
        if result.exact_duplicate_count:
            rejection_counts["exact_duplicate"] += result.exact_duplicate_count
        if result.near_duplicate_count:
            rejection_counts["near_duplicate"] += result.near_duplicate_count
        return MaterialReport(
            parsed_count=len(candidates),
            accepted_count=len(result.accepted),
            inserted_count=inserted_count,
            exact_duplicate_count=result.exact_duplicate_count,
            near_duplicate_count=result.near_duplicate_count,
            rejected_count=rejected_count,
            rejection_counts=dict(rejection_counts),
            samples=[item.body[:80] for item in result.accepted[:3]],
        )

    @staticmethod
    def _count_rows(rows: Any) -> dict[str, int]:
        result: dict[str, int] = {}
        for key, count in rows:
            result[key] = count
        return result
