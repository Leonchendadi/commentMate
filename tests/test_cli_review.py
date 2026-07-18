from __future__ import annotations

import sys
from pathlib import Path

from commentmate.cli.main import main
from commentmate.services.material_review import PendingMaterial, ReviewSuggestion


class FakeReviewService:
    def __init__(self, database_url: str, suggester: object | None = None) -> None:
        self.database_url = database_url
        self.suggester = suggester
        self.published: list[tuple[str, ReviewSuggestion]] = []
        self.deleted: list[str] = []

    def list_pending_materials(self, limit: int) -> list[PendingMaterial]:
        assert limit == 10
        return [
            PendingMaterial(
                id="mat-1",
                body="房间干净，前台热情，整体入住过程顺利，停车也方便。",
                source_platform="meituan",
                source_hotel="来源酒店",
            )
        ]

    def build_suggestion(self, material: PendingMaterial) -> ReviewSuggestion:
        assert material.id == "mat-1"
        return ReviewSuggestion(
            body="房间干净，前台服务热情，停车方便，整体入住体验比较顺畅。",
            selling_point_ids=["clean", "frontdesk", "parking"],
            tone="自然简短",
        )

    def publish_review(self, material_id: str, suggestion: ReviewSuggestion) -> object:
        self.published.append((material_id, suggestion))
        return type("PublishedReview", (), {"id": f"approved_{material_id}"})()

    def delete_pending_material(self, material_id: str) -> None:
        self.deleted.append(material_id)


def test_cli_review_accepts_llm_suggestion_and_publishes(
    monkeypatch: object, tmp_path: Path, capsys: object
) -> None:
    database_url = f"sqlite:///{tmp_path / 'cli-review.db'}"
    service = FakeReviewService(database_url)
    monkeypatch.setattr(
        "commentmate.cli.main.MaterialReviewService",
        lambda *args, **kwargs: service,
    )
    monkeypatch.setattr(
        "commentmate.cli.main.OpenAIReviewSuggester",
        lambda *args, **kwargs: object(),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["commentmate", "--database-url", database_url, "materials", "review"],
    )
    inputs = iter(["1"])
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    main()

    output = capsys.readouterr().out
    assert "mat-1" in output
    assert "建议卖点: clean, frontdesk, parking" in output
    assert service.published == [
        (
            "mat-1",
            ReviewSuggestion(
                body="房间干净，前台服务热情，停车方便，整体入住体验比较顺畅。",
                selling_point_ids=["clean", "frontdesk", "parking"],
                tone="自然简短",
            ),
        )
    ]


def test_cli_review_deletes_negative_material_without_publishing(
    monkeypatch: object, tmp_path: Path, capsys: object
) -> None:
    database_url = f"sqlite:///{tmp_path / 'cli-review.db'}"
    service = FakeReviewService(database_url)
    monkeypatch.setattr(
        "commentmate.cli.main.MaterialReviewService",
        lambda *args, **kwargs: service,
    )
    monkeypatch.setattr(
        "commentmate.cli.main.OpenAIReviewSuggester",
        lambda *args, **kwargs: object(),
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["commentmate", "--database-url", database_url, "materials", "review"],
    )
    inputs = iter(["4", "3"])
    prompts: list[str] = []
    monkeypatch.setattr("builtins.input", lambda prompt: prompts.append(prompt) or next(inputs))

    main()

    output = capsys.readouterr().out
    assert prompts == ["选择操作 [1=接受 2=修改后接受 3=跳过 4=删除明显差评]: "]
    assert "已删除 mat-1" in output
    assert service.deleted == ["mat-1"]
    assert service.published == []
