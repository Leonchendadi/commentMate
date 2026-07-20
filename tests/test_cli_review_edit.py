from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from commentmate.cli.main import main
from commentmate.services.review_edit import ReviewExportReport, ReviewImportReport


class FakeReviewEditService:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        self.export_calls: list[tuple[str, Path]] = []
        self.import_calls: list[tuple[str, Path, bool]] = []

    def export_reviews(self, store_id: str, output: Path) -> ReviewExportReport:
        self.export_calls.append((store_id, output))
        return ReviewExportReport(store_id=store_id, output=str(output), exported_count=191)

    def import_reviews(
        self, store_id: str, input_path: Path, *, dry_run: bool = False
    ) -> ReviewImportReport:
        self.import_calls.append((store_id, input_path, dry_run))
        return ReviewImportReport(
            store_id=store_id,
            input_count=191,
            changed_count=12,
            unchanged_count=179,
            dry_run=dry_run,
        )


def test_cli_exports_store_reviews(monkeypatch: object, tmp_path: Path, capsys: object) -> None:
    service = FakeReviewEditService("sqlite:///ignored.db")
    output = tmp_path / "ruihao.jsonl"
    monkeypatch.setattr("commentmate.cli.main.ReviewEditService", lambda _: service)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "commentmate",
            "--database-url",
            "sqlite:///test.db",
            "reviews",
            "export-edit",
            "--store",
            "ruihao-international",
            str(output),
        ],
    )

    main()

    assert service.export_calls == [("ruihao-international", output)]
    assert json.loads(capsys.readouterr().out) == {
        "store_id": "ruihao-international",
        "output": str(output),
        "exported_count": 191,
    }


@pytest.mark.parametrize("dry_run", [False, True])
def test_cli_imports_store_review_edits(
    monkeypatch: object, tmp_path: Path, capsys: object, dry_run: bool
) -> None:
    service = FakeReviewEditService("sqlite:///ignored.db")
    input_path = tmp_path / "ruihao.jsonl"
    monkeypatch.setattr("commentmate.cli.main.ReviewEditService", lambda _: service)
    argv = [
        "commentmate",
        "--database-url",
        "sqlite:///test.db",
        "reviews",
        "import-edit",
        "--store",
        "ruihao-international",
        str(input_path),
    ]
    if dry_run:
        argv.append("--dry-run")
    monkeypatch.setattr(sys, "argv", argv)

    main()

    assert service.import_calls == [("ruihao-international", input_path, dry_run)]
    assert json.loads(capsys.readouterr().out) == {
        "store_id": "ruihao-international",
        "input_count": 191,
        "changed_count": 12,
        "unchanged_count": 179,
        "dry_run": dry_run,
    }


def test_cli_review_edit_requires_store(monkeypatch: object, tmp_path: Path) -> None:
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "commentmate",
            "--database-url",
            "sqlite:///test.db",
            "reviews",
            "export-edit",
            str(tmp_path / "reviews.jsonl"),
        ],
    )

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 2
