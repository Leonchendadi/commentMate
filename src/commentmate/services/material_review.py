"""Interactive review publishing from raw materials to live reviews."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import cast

import httpx
from opencc import OpenCC  # type: ignore[import-untyped]
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from commentmate.core.mvp0 import DEFAULT_STORE_ID, REVIEW_TEMPLATES, SELLING_POINTS
from commentmate.db.models import Review, ReviewMaterial

MIN_REVIEW_BODY_LENGTH = 20
MAX_REWRITE_SHRINK_RATIO = 0.8
VOICE_MARKERS = (
    "老板大气",
    "五星好评",
    "真的是",
    "审美在线",
    "物超所值",
    "性价比超高",
    "超出预期",
)
HK_TRADITIONAL_TO_SIMPLIFIED = OpenCC("hk2s")
TRADITIONAL_TO_SIMPLIFIED = OpenCC("t2s")


@dataclass(frozen=True)
class PendingMaterial:
    id: str
    body: str
    source_platform: str
    source_hotel: str


@dataclass(frozen=True)
class ReviewSuggestion:
    body: str
    selling_point_ids: list[str]
    tone: str


def allowed_selling_point_ids() -> set[str]:
    return {item.id for item in SELLING_POINTS}


def allowed_tones() -> set[str]:
    return {item.tone for item in REVIEW_TEMPLATES}


def validate_review_suggestion(suggestion: ReviewSuggestion) -> None:
    body = suggestion.body.strip()
    if len(body) < MIN_REVIEW_BODY_LENGTH:
        raise ValueError("body must be at least 20 characters")
    valid_ids = allowed_selling_point_ids()
    unknown = [item for item in suggestion.selling_point_ids if item not in valid_ids]
    if unknown:
        raise ValueError(f"unknown selling point: {unknown[0]}")
    if suggestion.tone not in allowed_tones():
        raise ValueError(f"unsupported tone: {suggestion.tone}")


def _normalize_for_length_check(text: str) -> str:
    return "".join(char for char in text if not char.isspace())


def _normalize_review_body(text: str) -> str:
    hk_normalized = cast(str, HK_TRADITIONAL_TO_SIMPLIFIED.convert(text))
    return cast(str, TRADITIONAL_TO_SIMPLIFIED.convert(hk_normalized)).strip()


def _latin_letter_count(text: str) -> int:
    return sum(1 for char in text if char.isascii() and char.isalpha())


def _cjk_character_count(text: str) -> int:
    return sum(1 for char in text if "\u4e00" <= char <= "\u9fff")


def _looks_english_source(text: str) -> bool:
    latin_letters = _latin_letter_count(text)
    if latin_letters < 8:
        return False
    return latin_letters >= _cjk_character_count(text)


def _missing_voice_markers(source: str, suggestion: str) -> list[str]:
    return [marker for marker in VOICE_MARKERS if marker in source and marker not in suggestion]


def _should_preserve_source_body(source: str, suggestion: str) -> bool:
    source_body = _normalize_review_body(source)
    suggestion_body = _normalize_review_body(suggestion)
    if not source_body or source_body == suggestion_body:
        return False
    if _looks_english_source(source_body):
        return False
    if _missing_voice_markers(source_body, suggestion_body):
        return True
    source_length = len(_normalize_for_length_check(source_body))
    suggestion_length = len(_normalize_for_length_check(suggestion_body))
    return source_length >= 40 and suggestion_length < source_length * MAX_REWRITE_SHRINK_RATIO


class OpenAIReviewSuggester:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("set OPENAI_API_KEY before running materials review")
        self.model = model or os.environ.get("OPENAI_MODEL")
        if not self.model:
            raise ValueError("set OPENAI_MODEL before running materials review")
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "").rstrip("/")
        if not self.base_url:
            raise ValueError("set OPENAI_BASE_URL before running materials review")
        self.timeout = timeout

    def suggest(self, material: PendingMaterial) -> ReviewSuggestion:
        prompt = self._prompt(material)
        with httpx.Client(timeout=self.timeout, trust_env=False) as client:
            response = client.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
            )
            response.raise_for_status()
        payload = response.json()
        suggestion = ReviewSuggestion(**json.loads(self._extract_text(payload)))
        suggestion = ReviewSuggestion(
            body=_normalize_review_body(suggestion.body),
            selling_point_ids=suggestion.selling_point_ids,
            tone=suggestion.tone,
        )
        if _should_preserve_source_body(material.body, suggestion.body):
            suggestion = ReviewSuggestion(
                body=_normalize_review_body(material.body),
                selling_point_ids=suggestion.selling_point_ids,
                tone=suggestion.tone,
            )
        validate_review_suggestion(suggestion)
        return suggestion

    @staticmethod
    def _prompt(material: PendingMaterial) -> str:
        points = ", ".join(sorted(allowed_selling_point_ids()))
        tones = ", ".join(sorted(allowed_tones()))
        return (
            "你是酒店好评审核助手。基于提供的原始素材，做一条最小幅度修订的正式评论建议。"
            "要求：保持事实保守，不添加素材里没有的设施承诺，不夸大，不要出现平台名、用户名或隐私。"
            "正文必须以原文优先，尽量保留原句顺序和措辞；如果原文已经基本通顺，只做标点、空格和明显病句修正。"
            "保留原文里有人说话感的口语表达和情绪尾巴，例如感叹、强调和自然口语评价。"
            "不要为了更像成品文案而重写，不要删弱这些表达。"
            "最终正文必须统一输出为自然、地道的简体中文；如果原文是繁体中文或英文，也要转成简体中文。"
            "只有在涉及隐私、平台名、用户名、明显不通顺或事实风险时，才允许删除或替换对应片段。"
            "只输出 JSON 对象，不要输出 Markdown。"
            f"selling_point_ids 只能从这些值里选择：{points}。"
            f"tone 只能从这些值里选择：{tones}。"
            'JSON 格式必须是 {"body": "...", "selling_point_ids": ["..."], "tone": "..."}。'
            f"原始素材：{material.body}"
        )

    @staticmethod
    def _extract_text(payload: dict[str, object]) -> str:
        choices = payload.get("choices")
        if isinstance(choices, list):
            texts: list[str] = []
            for item in choices:
                if not isinstance(item, dict):
                    continue
                message = item.get("message")
                if not isinstance(message, dict):
                    continue
                content = message.get("content")
                if isinstance(content, str) and content.strip():
                    texts.append(content)
            if texts:
                return "\n".join(texts)
        output_text = payload.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            return output_text
        output = payload.get("output")
        if isinstance(output, list):
            legacy_texts: list[str] = []
            for item in output:
                if not isinstance(item, dict):
                    continue
                content = item.get("content")
                if not isinstance(content, list):
                    continue
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    text = block.get("text")
                    if isinstance(text, str) and text.strip():
                        legacy_texts.append(text)
            if legacy_texts:
                return "\n".join(legacy_texts)
        raise ValueError("OpenAI response did not contain readable text")


class MaterialReviewService:
    def __init__(self, database_url: str, suggester: OpenAIReviewSuggester | None = None) -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(database_url, connect_args=connect_args)
        self._suggester = suggester

    def list_pending_materials(self, limit: int = 10) -> list[PendingMaterial]:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        with Session(self.engine) as db:
            materials = list(
                db.scalars(
                    select(ReviewMaterial)
                    .where(ReviewMaterial.status == "pending_rewrite")
                    .order_by(ReviewMaterial.created_at, ReviewMaterial.id)
                    .limit(limit)
                )
            )
            return [
                PendingMaterial(
                    id=item.id,
                    body=item.body,
                    source_platform=item.source_platform,
                    source_hotel=item.source_hotel,
                )
                for item in materials
            ]

    def build_suggestion(self, material: PendingMaterial) -> ReviewSuggestion:
        suggester = self._suggester or OpenAIReviewSuggester()
        suggestion = suggester.suggest(material)
        validate_review_suggestion(suggestion)
        return suggestion

    def delete_pending_material(self, material_id: str) -> None:
        with Session(self.engine) as db:
            material = db.get(ReviewMaterial, material_id)
            if material is None:
                raise ValueError("material not found")
            if material.status != "pending_rewrite":
                raise ValueError(f"material is not deletable: {material.status}")
            db.delete(material)
            db.commit()

    def publish_review(self, material_id: str, suggestion: ReviewSuggestion) -> Review:
        validate_review_suggestion(suggestion)
        review_id = f"approved_{material_id}"
        with Session(self.engine) as db:
            material = db.get(ReviewMaterial, material_id)
            if material is None:
                raise ValueError("material not found")
            if material.status not in {"pending_rewrite", "approved"}:
                raise ValueError(f"material is not publishable: {material.status}")
            review = db.get(Review, review_id)
            if review is None:
                review = Review(id=review_id)
                db.add(review)
            review.store_id = DEFAULT_STORE_ID
            review.selling_point_ids = list(dict.fromkeys(suggestion.selling_point_ids))
            review.body = suggestion.body.strip()
            review.tone = suggestion.tone
            review.enabled = True
            review.fallback = False
            material.status = "approved"
            db.commit()
            db.refresh(review)
            db.expunge(review)
            return review
