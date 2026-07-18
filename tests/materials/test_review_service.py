from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from commentmate.core.mvp0 import DEFAULT_STORE_ID
from commentmate.db.models import Base, ImportBatch, Review, ReviewMaterial
from commentmate.services.material_review import (
    MaterialReviewService,
    OpenAIReviewSuggester,
    PendingMaterial,
    ReviewSuggestion,
    validate_review_suggestion,
)


@pytest.fixture
def review_service(tmp_path: Path) -> MaterialReviewService:
    database_url = f"sqlite:///{tmp_path / 'review-service.db'}"
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        batch = ImportBatch(
            id="batch-1",
            source_platform="meituan",
            source_reference_hash="source-hash",
            source_hotel="来源酒店",
            parsed_count=3,
            accepted_count=3,
            inserted_count=3,
            exact_duplicate_count=0,
            near_duplicate_count=0,
            rejected_count=0,
            rejection_counts={},
            result="completed",
        )
        db.add(batch)
        db.add_all(
            [
                ReviewMaterial(
                    id="mat-1",
                    body="房间很干净，前台很热情，整体住下来比较省心，停车也方便。",
                    source_platform="meituan",
                    source_hotel="来源酒店",
                    exact_fingerprint="fingerprint-1",
                    similarity_fingerprint="similarity-1",
                    status="pending_rewrite",
                    import_batch_id=batch.id,
                ),
                ReviewMaterial(
                    id="mat-2",
                    body="位置方便，晚上休息安静，房间收拾得整洁，适合短住和出差。",
                    source_platform="trip",
                    source_hotel="来源酒店",
                    exact_fingerprint="fingerprint-2",
                    similarity_fingerprint="similarity-2",
                    status="pending_rewrite",
                    import_batch_id=batch.id,
                ),
                ReviewMaterial(
                    id="mat-3",
                    body="已经通过的素材不应该再次出现在待审核列表里。",
                    source_platform="trip",
                    source_hotel="来源酒店",
                    exact_fingerprint="fingerprint-3",
                    similarity_fingerprint="similarity-3",
                    status="approved",
                    import_batch_id=batch.id,
                ),
            ]
        )
        db.commit()
    return MaterialReviewService(database_url)


def test_pending_materials_are_limited_and_sorted(review_service: MaterialReviewService) -> None:
    materials = review_service.list_pending_materials(limit=1)

    assert [item.id for item in materials] == ["mat-1"]


def test_delete_pending_material_removes_only_current_material(
    review_service: MaterialReviewService,
) -> None:
    review_service.delete_pending_material("mat-1")

    with Session(review_service.engine) as db:
        deleted = db.get(ReviewMaterial, "mat-1")
        untouched = db.get(ReviewMaterial, "mat-2")
    assert deleted is None
    assert untouched is not None
    assert [item.id for item in review_service.list_pending_materials()] == ["mat-2"]


def test_publish_review_creates_review_and_marks_material_approved(
    review_service: MaterialReviewService,
) -> None:
    suggestion = ReviewSuggestion(
        body="房间干净，前台接待热情，停车方便，整个入住过程比较顺畅。",
        selling_point_ids=["clean", "frontdesk", "parking"],
        tone="自然简短",
    )

    published = review_service.publish_review("mat-1", suggestion)

    assert published.id == "approved_mat-1"
    with Session(review_service.engine) as db:
        review = db.get(Review, "approved_mat-1")
        material = db.get(ReviewMaterial, "mat-1")
    assert review is not None
    assert review.store_id == DEFAULT_STORE_ID
    assert review.body == suggestion.body
    assert review.selling_point_ids == suggestion.selling_point_ids
    assert review.tone == suggestion.tone
    assert review.enabled is True
    assert review.fallback is False
    assert material is not None
    assert material.status == "approved"


def test_publish_review_is_idempotent_for_same_material(
    review_service: MaterialReviewService,
) -> None:
    first = ReviewSuggestion(
        body="房间收拾得干净，前台服务热情，停车也比较方便，整体体验不错。",
        selling_point_ids=["clean", "frontdesk", "parking"],
        tone="自然简短",
    )
    second = ReviewSuggestion(
        body="房间卫生不错，前台沟通顺畅，停车省心，短住体验比较轻松。",
        selling_point_ids=["clean", "frontdesk", "parking"],
        tone="口语化",
    )

    review_service.publish_review("mat-1", first)
    review_service.publish_review("mat-1", second)

    with Session(review_service.engine) as db:
        reviews = list(db.scalars(select(Review).where(Review.id == "approved_mat-1")))
        material = db.get(ReviewMaterial, "mat-1")
    assert len(reviews) == 1
    assert reviews[0].body == second.body
    assert reviews[0].tone == second.tone
    assert material is not None
    assert material.status == "approved"


def test_validate_review_suggestion_rejects_unknown_fields() -> None:
    with pytest.raises(ValueError, match="unknown selling point"):
        validate_review_suggestion(
            ReviewSuggestion(
                body="这条评论正文足够长，可以进入正式评论校验。",
                selling_point_ids=["unknown"],
                tone="自然简短",
            )
        )

    with pytest.raises(ValueError, match="unsupported tone"):
        validate_review_suggestion(
            ReviewSuggestion(
                body="这条评论正文足够长，可以进入正式评论校验。",
                selling_point_ids=["clean"],
                tone="未知语气",
            )
        )


def test_openai_review_suggester_requires_all_llm_settings(monkeypatch: object) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIReviewSuggester()

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    with pytest.raises(ValueError, match="OPENAI_MODEL"):
        OpenAIReviewSuggester()

    monkeypatch.setenv("OPENAI_MODEL", "mimo-v2.5")
    with pytest.raises(ValueError, match="OPENAI_BASE_URL"):
        OpenAIReviewSuggester()


def test_openai_review_suggester_uses_chat_completions_json_mode() -> None:
    suggester = OpenAIReviewSuggester(
        api_key="test-key",
        model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    material = PendingMaterial(
        id="mat-1",
        body="房间很干净，前台很热情，整体住下来比较省心，停车也方便。",
        source_platform="meituan",
        source_hotel="来源酒店",
    )
    suggestion = {
        "body": "房间干净整洁，前台接待热情，停车也方便，整体入住过程比较省心。",
        "selling_point_ids": ["clean", "frontdesk", "parking"],
        "tone": "自然简短",
    }

    with patch("commentmate.services.material_review.httpx.Client") as client:
        response = client.return_value.__enter__.return_value.post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(suggestion, ensure_ascii=False),
                    }
                }
            ]
        }

        result = suggester.suggest(material)

    assert result == ReviewSuggestion(**suggestion)
    assert client.call_args.kwargs["trust_env"] is False
    post_call = client.return_value.__enter__.return_value.post.call_args
    assert post_call.args[0] == "https://api.deepseek.com/chat/completions"
    assert post_call.kwargs["headers"]["Authorization"] == "Bearer test-key"
    assert post_call.kwargs["json"] == {
        "model": "deepseek-v4-flash",
        "messages": [{"role": "user", "content": suggester._prompt(material)}],
        "response_format": {"type": "json_object"},
    }


def test_openai_review_suggester_prompt_requires_minimal_edits_and_voice_preservation() -> None:
    material = PendingMaterial(
        id="mat-voice",
        body="位置好找，房间干净，老板大气！",
        source_platform="meituan",
        source_hotel="来源酒店",
    )

    prompt = OpenAIReviewSuggester(api_key="test-key", model="deepseek-v4-flash", base_url="https://api.deepseek.com")._prompt(
        material
    )

    assert "最小幅度修订" in prompt
    assert "保留原文里有人说话感的口语表达和情绪尾巴" in prompt
    assert "不要为了更像成品文案而重写" in prompt
    assert "最终正文必须统一输出为自然、地道的简体中文" in prompt


def test_openai_review_suggester_falls_back_to_source_when_llm_strips_voice() -> None:
    suggester = OpenAIReviewSuggester(
        api_key="test-key",
        model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    material = PendingMaterial(
        id="mat-voice",
        body=(
            "位置好找 ，房间干净，服务热情，性价比超高，酒店设计感十足，审美在线，"
            "随手一拍都是大片五星好评这个价格能住到这种品质的酒店，真的是物超所值，老板大气！"
        ),
        source_platform="meituan",
        source_hotel="博瑞酒店",
    )
    stripped_voice = {
        "body": (
            "位置好找，房间干净，服务热情，性价比超高。酒店设计感十足，审美在线，"
            "随手一拍都是大片。这个价格能住到这种品质的酒店，物超所值。"
        ),
        "selling_point_ids": ["location", "clean", "frontdesk"],
        "tone": "口语化",
    }

    with patch("commentmate.services.material_review.httpx.Client") as client:
        response = client.return_value.__enter__.return_value.post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(stripped_voice, ensure_ascii=False),
                    }
                }
            ]
        }

        result = suggester.suggest(material)

    assert result == ReviewSuggestion(
        body=material.body,
        selling_point_ids=["location", "clean", "frontdesk"],
        tone="口语化",
    )


def test_openai_review_suggester_converts_traditional_chinese_to_simplified() -> None:
    suggester = OpenAIReviewSuggester(
        api_key="test-key",
        model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    material = PendingMaterial(
        id="mat-trip",
        body=(
            "酒店地理位置優越好找，前台服務好，會根據需求，主動給我們換好升級房間，"
            "停車很方便，設施較齊全，房間也比較舒適採光好，衞生間乾濕分離，性價比不錯，"
            "前台服務感覺真的蠻好的"
        ),
        source_platform="trip",
        source_hotel="瑞豪酒店",
    )
    traditional_suggestion = {
        "body": (
            "酒店地理位置優越好找，前台服務好，會根據需求，主動給我們換好升級房間，"
            "停車很方便，設施較齊全，房間也比較舒適、採光好，衛生間乾濕分離，性價比不錯，"
            "前台服務感覺真的蠻好的。"
        ),
        "selling_point_ids": ["location", "frontdesk", "parking", "clean"],
        "tone": "口语化",
    }

    with patch("commentmate.services.material_review.httpx.Client") as client:
        response = client.return_value.__enter__.return_value.post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(traditional_suggestion, ensure_ascii=False),
                    }
                }
            ]
        }

        result = suggester.suggest(material)

    assert result.body == (
        "酒店地理位置优越好找，前台服务好，会根据需求，主动给我们换好升级房间，"
        "停车很方便，设施较齐全，房间也比较舒适、采光好，卫生间干湿分离，性价比不错，"
        "前台服务感觉真的蛮好的。"
    )


def test_openai_review_suggester_converts_hk_variant_characters_to_simplified() -> None:
    suggester = OpenAIReviewSuggester(
        api_key="test-key",
        model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    material = PendingMaterial(
        id="mat-trip-hk",
        body=(
            "設施：酒店等房間設定很棒👍🏻，東西齊全 衞生：房間衞生打掃的很乾凈，入住很安心 "
            "環境：安全環境很好， 服務：工作人員服務態度很好，親切熱情，很好"
        ),
        source_platform="trip",
        source_hotel="瑞豪酒店",
    )
    traditional_suggestion = {
        "body": (
            "设施：酒店等房间设定很棒，东西齐全。衞生：房间衞生打扫得很干净，入住很安心。"
            "环境：安全环境很好。服务：工作人员服务态度很好，亲切热情，很好。"
        ),
        "selling_point_ids": ["clean", "frontdesk"],
        "tone": "口语化",
    }

    with patch("commentmate.services.material_review.httpx.Client") as client:
        response = client.return_value.__enter__.return_value.post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(traditional_suggestion, ensure_ascii=False),
                    }
                }
            ]
        }

        result = suggester.suggest(material)

    assert result.body == (
        "设施：酒店等房间设定很棒，东西齐全。卫生：房间卫生打扫得很干净，入住很安心。"
        "环境：安全环境很好。服务：工作人员服务态度很好，亲切热情，很好。"
    )


def test_openai_review_suggester_keeps_chinese_translation_for_english_source() -> None:
    suggester = OpenAIReviewSuggester(
        api_key="test-key",
        model="deepseek-v4-flash",
        base_url="https://api.deepseek.com",
    )
    material = PendingMaterial(
        id="mat-en",
        body=(
            "Great location, very helpful front desk, clean room, and convenient parking. "
            "The stay felt smooth and comfortable."
        ),
        source_platform="trip",
        source_hotel="来源酒店",
    )
    translated_suggestion = {
        "body": "位置很好，前台很热心，房间干净，停车方便，整体住起来顺畅又舒服。",
        "selling_point_ids": ["location", "frontdesk", "clean", "parking"],
        "tone": "自然简短",
    }

    with patch("commentmate.services.material_review.httpx.Client") as client:
        response = client.return_value.__enter__.return_value.post.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(translated_suggestion, ensure_ascii=False),
                    }
                }
            ]
        }

        result = suggester.suggest(material)

    assert result == ReviewSuggestion(**translated_suggestion)
