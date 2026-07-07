"""MVP0 business rules for the review-copying flow."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

DEFAULT_STORE_ID = "nanning-wanjing"
DEFAULT_STORE_NAME = "南宁万景商务酒店"


@dataclass(frozen=True)
class SellingPoint:
    id: str
    name: str
    default_selected: bool = False


@dataclass(frozen=True)
class ReviewTemplate:
    id: str
    store_id: str | None
    selling_point_ids: tuple[str, ...]
    body: str
    tone: str
    enabled: bool = True
    fallback: bool = False


SELLING_POINTS: tuple[SellingPoint, ...] = (
    SellingPoint("clean", "卫生干净", True),
    SellingPoint("frontdesk", "前台热情", True),
    SellingPoint("parking", "停车方便", True),
    SellingPoint("breakfast", "早餐不错"),
    SellingPoint("location", "位置方便"),
    SellingPoint("quiet", "房间安静"),
)


REVIEW_TEMPLATES: tuple[ReviewTemplate, ...] = (
    ReviewTemplate(
        "r001",
        DEFAULT_STORE_ID,
        ("clean", "frontdesk", "parking"),
        "这次入住体验挺好，房间卫生收拾得比较干净，前台办理入住和退房都很热情。酒店停车也方便，整体住下来比较省心，下次来南宁还会考虑这里。",
        "自然简短",
    ),
    ReviewTemplate(
        "r002",
        DEFAULT_STORE_ID,
        ("clean", "frontdesk", "parking"),
        "房间干净整洁，床品看着也舒服，前台沟通很顺畅，办理手续速度快。停车位置比较方便，对自驾过来的客人挺友好，整体体验满意。",
        "细节完整",
    ),
    ReviewTemplate(
        "r003",
        DEFAULT_STORE_ID,
        ("clean", "frontdesk", "parking"),
        "住下来感觉不错，卫生做得干净，前台态度也好，有问题都能及时回应。停车不用太折腾，退房也很快，是一次比较省心的入住。",
        "口语化",
    ),
    ReviewTemplate(
        "r004",
        DEFAULT_STORE_ID,
        ("clean", "frontdesk"),
        "酒店房间整体很干净，入住时前台接待热情，退房也比较利落。短暂停留一晚很方便，整体服务和卫生都让人放心。",
        "自然简短",
    ),
    ReviewTemplate(
        "r005",
        DEFAULT_STORE_ID,
        ("clean", "quiet"),
        "房间卫生不错，整体布置简单舒服，晚上休息也比较安静。对出差入住来说挺合适，住一晚下来没有什么负担。",
        "口语化",
    ),
    ReviewTemplate(
        "r006",
        DEFAULT_STORE_ID,
        ("frontdesk", "location"),
        "前台服务态度很好，沟通起来很顺畅，入住和退房都没有耽误时间。酒店位置也方便，附近办事和出行都比较省心。",
        "细节完整",
    ),
    ReviewTemplate(
        "r007",
        DEFAULT_STORE_ID,
        ("breakfast", "clean"),
        "房间卫生保持得不错，早餐也比预期方便，早上不用再专门出去找吃的。整体住下来比较顺，适合出差或短住。",
        "自然简短",
    ),
    ReviewTemplate(
        "r008",
        DEFAULT_STORE_ID,
        ("parking", "location"),
        "酒店位置好找，开车过来停车也方便，入住流程比较快。整体没有复杂的地方，出行和休息都挺省心。",
        "口语化",
    ),
    ReviewTemplate(
        "r009",
        DEFAULT_STORE_ID,
        ("frontdesk", "quiet"),
        "前台接待比较热情，沟通问题很耐心，房间晚上也安静。整体入住体验稳定，适合需要好好休息的客人。",
        "细节完整",
    ),
    ReviewTemplate(
        "r010",
        DEFAULT_STORE_ID,
        ("clean", "location", "frontdesk"),
        "酒店位置方便，房间卫生也干净，前台服务态度好，办理入住退房都很快。整体体验比较踏实，下次有需要还会考虑。",
        "自然简短",
    ),
    ReviewTemplate(
        "f001",
        None,
        (),
        "这次入住整体感觉不错，房间收拾得比较干净，前台沟通也顺畅。办理入住和退房都比较快，住下来比较省心。",
        "自然简短",
        fallback=True,
    ),
    ReviewTemplate(
        "f002",
        None,
        (),
        "整体体验比预期好，服务沟通顺畅，房间基础卫生也不错。短住一晚挺方便，流程简单，不需要花太多时间处理入住退房。",
        "细节完整",
        fallback=True,
    ),
    ReviewTemplate(
        "f003",
        None,
        (),
        "住得还挺顺利，房间干净，前台办事也快。对临时出行来说比较省心，整体是一次舒服的入住体验。",
        "口语化",
        fallback=True,
    ),
)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def choose_candidates(selected_ids: list[str], offset: int, count: int = 3) -> list[ReviewTemplate]:
    selected = set(selected_ids)
    store_reviews = [
        review
        for review in REVIEW_TEMPLATES
        if review.enabled and review.store_id == DEFAULT_STORE_ID and not review.fallback
    ]

    def score(review: ReviewTemplate) -> tuple[int, int]:
        review_points = set(review.selling_point_ids)
        matched = len(selected & review_points)
        covers_all = int(bool(selected) and selected.issubset(review_points))
        return (covers_all, matched)

    ranked = sorted(store_reviews, key=score, reverse=True)
    matched = [review for review in ranked if score(review)[1] > 0]
    fallback = [review for review in REVIEW_TEMPLATES if review.enabled and review.fallback]
    matched_ids = {item.id for item in matched}
    pool = matched + [review for review in fallback if review.id not in matched_ids]
    if not pool:
        return []

    unique_pool = list(dict.fromkeys(pool))
    start = (offset * count) % len(unique_pool)
    rotated = unique_pool[start:] + unique_pool[:start]
    candidates = rotated[:count]
    if len(candidates) < count:
        candidates.extend(unique_pool[: count - len(candidates)])
    return candidates


def selling_point_names(ids: list[str]) -> list[str]:
    by_id = {point.id: point.name for point in SELLING_POINTS}
    return [by_id[item] for item in ids if item in by_id]
