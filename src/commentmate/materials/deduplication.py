"""Content fingerprints and conservative near-duplicate matching."""

from __future__ import annotations

import hashlib
import re
import unicodedata

NON_SEMANTIC_RE = re.compile(r"[\s，。！？；：、,.!?;:'\"“”‘’（）()\[\]【】]+")


def comparison_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).lower()
    return NON_SEMANTIC_RE.sub("", normalized)


def exact_fingerprint(value: str) -> str:
    return hashlib.sha256(comparison_text(value).encode("utf-8")).hexdigest()


def similarity_fingerprint(value: str) -> str:
    grams = sorted(_ngrams(comparison_text(value), 3))
    return hashlib.sha256("|".join(grams).encode("utf-8")).hexdigest()


def is_near_duplicate(left: str, right: str, threshold: float = 0.30) -> bool:
    left_grams = _ngrams(comparison_text(left), 2)
    right_grams = _ngrams(comparison_text(right), 2)
    if not left_grams or not right_grams:
        return False
    return len(left_grams & right_grams) / len(left_grams | right_grams) >= threshold


def _ngrams(value: str, size: int) -> set[str]:
    if len(value) < size:
        return {value} if value else set()
    return {value[index : index + size] for index in range(len(value) - size + 1)}
