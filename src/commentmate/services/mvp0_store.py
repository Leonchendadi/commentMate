"""Database-backed MVP0 service."""

from __future__ import annotations

import csv
import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from io import StringIO
from typing import Any

import bcrypt
from sqlalchemy import Engine, create_engine, delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from commentmate.core.mvp0 import (
    DEFAULT_STORE_ID,
    DEFAULT_STORE_NAME,
    REVIEW_TEMPLATES,
    SELLING_POINTS,
    selling_point_names,
)
from commentmate.db.models import (
    Account,
    Base,
    LoginSession,
    QrCode,
    Review,
    ReviewCopyEvent,
    Store,
    Visit,
)
from commentmate.services.lifecycle import SHANGHAI, expires_at_for


@dataclass(frozen=True)
class AuthenticatedAccount:
    id: str
    store_id: str


class Mvp0Store:
    def __init__(self, database_url: str, initial_password: str | None = None) -> None:
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(database_url, connect_args=connect_args)
        Base.metadata.create_all(self.engine)
        self._seed(initial_password)

    def _seed(self, initial_password: str | None) -> None:
        with Session(self.engine) as db:
            if db.get(Store, DEFAULT_STORE_ID) is None:
                db.add(Store(id=DEFAULT_STORE_ID, name=DEFAULT_STORE_NAME, status="enabled"))
            existing_account = db.scalar(select(Account).where(Account.phone == "13800001111"))
            if initial_password and existing_account is None:
                db.add(
                    Account(
                        id="frontdesk-001",
                        phone="13800001111",
                        password_hash=bcrypt.hashpw(
                            initial_password.encode(), bcrypt.gensalt()
                        ).decode(),
                        store_id=DEFAULT_STORE_ID,
                    )
                )
            for item in REVIEW_TEMPLATES:
                review = db.get(Review, item.id)
                if review is None:
                    review = Review(id=item.id)
                    db.add(review)
                review.store_id = item.store_id
                review.selling_point_ids = list(item.selling_point_ids)
                review.body = item.body
                review.tone = item.tone
                review.enabled = item.enabled
                review.fallback = item.fallback
            store_bases = [item for item in REVIEW_TEMPLATES if not item.fallback]
            fallback_bases = [item for item in REVIEW_TEMPLATES if item.fallback]
            endings = [
                "整体感受比较踏实。",
                "这次入住过程很顺利。",
                "短住体验让人满意。",
                "各项安排都比较省心。",
                "整体符合这次出行需要。",
                "住下来感觉轻松方便。",
                "这次选择没有让人失望。",
                "整体体验自然舒适。",
                "入住期间感受不错。",
            ]
            for index in range(90):
                base = store_bases[index % len(store_bases)]
                review_id = f"s{index + 11:03d}"
                review = db.get(Review, review_id)
                if review is None:
                    review = Review(id=review_id)
                    db.add(review)
                review.store_id = DEFAULT_STORE_ID
                review.selling_point_ids = list(base.selling_point_ids)
                review.body = f"{base.body} {endings[index % len(endings)]}"
                review.tone = base.tone
                review.enabled = True
                review.fallback = False
            for index in range(27):
                base = fallback_bases[index % len(fallback_bases)]
                review_id = f"g{index + 4:03d}"
                review = db.get(Review, review_id)
                if review is None:
                    review = Review(id=review_id)
                    db.add(review)
                review.store_id = None
                review.selling_point_ids = []
                review.body = f"{base.body} {endings[index % len(endings)]}"
                review.tone = base.tone
                review.enabled = True
                review.fallback = True
            db.commit()

    def login(self, phone: str, password: str) -> str | None:
        with Session(self.engine) as db:
            account = db.scalar(select(Account).where(Account.phone == phone))
            if account is None or not bcrypt.checkpw(
                password.encode(), account.password_hash.encode()
            ):
                return None
            db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
            token = secrets.token_urlsafe(32)
            db.add(
                LoginSession(
                    id=secrets.token_urlsafe(12),
                    account_id=account.id,
                    token_hash=self._token_hash(token),
                    expires_at=datetime.now(UTC) + timedelta(days=30),
                )
            )
            db.commit()
            return token

    def authenticate(self, token: str | None) -> AuthenticatedAccount | None:
        if not token:
            return None
        with Session(self.engine) as db:
            row = db.scalar(
                select(LoginSession).where(LoginSession.token_hash == self._token_hash(token))
            )
            if row is None or self._aware(row.expires_at) <= datetime.now(UTC):
                return None
            account = db.get(Account, row.account_id)
            return AuthenticatedAccount(account.id, account.store_id) if account else None

    def current_store(self, store_id: str) -> dict[str, Any]:
        with Session(self.engine) as db:
            store = db.get(Store, store_id)
            if store is None:
                raise LookupError("store missing")
            return {
                "id": store.id,
                "name": store.name,
                "status": store.status,
                "sellingPoints": [
                    {"id": p.id, "name": p.name, "default_selected": p.default_selected}
                    for p in SELLING_POINTS
                ],
                "defaultSellingPointIds": [p.id for p in SELLING_POINTS if p.default_selected],
            }

    def create_qrcode(self, store_id: str, selling_point_ids: list[str]) -> QrCode:
        valid = {point.id for point in SELLING_POINTS}
        cleaned = list(dict.fromkeys(item for item in selling_point_ids if item in valid))[:3]
        if not cleaned:
            cleaned = [point.id for point in SELLING_POINTS if point.default_selected]
        now = datetime.now(UTC)
        record = QrCode(
            id=secrets.token_urlsafe(8),
            store_id=store_id,
            selling_point_ids=cleaned,
            created_at=now,
            expires_at=expires_at_for(now),
            active=True,
            visit_count=0,
        )
        with Session(self.engine) as db:
            db.add(record)
            db.commit()
            db.refresh(record)
            db.expunge(record)
        return record

    def get_qrcode(self, qr_id: str) -> QrCode | None:
        with Session(self.engine) as db:
            item = db.get(QrCode, qr_id)
            if item:
                db.expunge(item)
            return item

    def create_visit(self, qr_id: str) -> Visit | None:
        with Session(self.engine) as db:
            qr = db.get(QrCode, qr_id)
            if qr is None or not qr.active or self._aware(qr.expires_at) <= datetime.now(UTC):
                return None
            reviews = list(db.scalars(select(Review).where(Review.enabled.is_(True))).all())
            selected = set(qr.selling_point_ids)
            store_reviews = [r for r in reviews if r.store_id == qr.store_id and not r.fallback]
            ranked = sorted(
                store_reviews,
                key=lambda r: (
                    int(bool(selected) and selected.issubset(set(r.selling_point_ids))),
                    len(selected & set(r.selling_point_ids)),
                ),
                reverse=True,
            )
            store_pool = [r for r in ranked if selected & set(r.selling_point_ids)]
            fallback_pool = [r for r in reviews if r.fallback]
            if not store_pool and not fallback_pool:
                return None
            latest_event_rows = db.execute(
                select(ReviewCopyEvent.review_id, func.max(ReviewCopyEvent.id))
                .where(ReviewCopyEvent.store_id == qr.store_id)
                .group_by(ReviewCopyEvent.review_id)
            ).tuples()
            latest_events: dict[str, int] = {
                review_id: event_id
                for review_id, event_id in latest_event_rows
                if event_id is not None
            }

            def queue_key(review: Review) -> tuple[int, float, str]:
                return (
                    (
                        0,
                        self._aware(review.created_at).timestamp(),
                        review.id,
                    )
                    if review.id not in latest_events
                    else (1, float(latest_events[review.id]), review.id)
                )

            store_pool.sort(key=queue_key)
            fallback_pool.sort(key=queue_key)
            candidates = store_pool[:3]
            candidates.extend(fallback_pool[: 3 - len(candidates)])
            candidates = (candidates + candidates)[:3]
            visit = Visit(
                id=secrets.token_urlsafe(10),
                qr_id=qr.id,
                created_at=datetime.now(UTC),
                candidate_ids=[r.id for r in candidates],
            )
            db.add(visit)
            db.commit()
            db.refresh(visit)
            db.expunge(visit)
            return visit

    def get_visit(self, visit_id: str) -> Visit | None:
        with Session(self.engine) as db:
            item = db.get(Visit, visit_id)
            if item:
                db.expunge(item)
            return item

    def mark_copied(self, visit_id: str, review_id: str) -> Visit | None:
        with Session(self.engine) as db:
            visit = db.get(Visit, visit_id)
            if visit is None or review_id not in visit.candidate_ids:
                return None
            qr = db.get(QrCode, visit.qr_id)
            if qr is None:
                return None
            try:
                with db.begin_nested():
                    db.add(
                        ReviewCopyEvent(
                            store_id=qr.store_id,
                            review_id=review_id,
                            visit_id=visit.id,
                        )
                    )
                    db.flush()
            except IntegrityError:
                duplicate_event_id = db.scalar(
                    select(ReviewCopyEvent.id).where(
                        ReviewCopyEvent.visit_id == visit.id,
                        ReviewCopyEvent.review_id == review_id,
                    )
                )
                if duplicate_event_id is None:
                    raise
            visit.copied_review_id = review_id
            visit.copied_at = datetime.now(UTC)
            db.commit()
            db.refresh(visit)
            db.expunge(visit)
            return visit

    def review_payloads(self, review_ids: list[str]) -> list[dict[str, Any]]:
        with Session(self.engine) as db:
            reviews = {r.id: r for r in db.scalars(select(Review).where(Review.id.in_(review_ids)))}
            return [
                {
                    "id": reviews[item].id,
                    "body": reviews[item].body,
                    "tone": reviews[item].tone,
                    "sellingPointIds": reviews[item].selling_point_ids,
                    "sellingPointNames": selling_point_names(reviews[item].selling_point_ids),
                    "fallback": reviews[item].fallback,
                }
                for item in review_ids
                if item in reviews
            ]

    def store_name_for_qr(self, qr_id: str) -> str:
        with Session(self.engine) as db:
            qr = db.get(QrCode, qr_id)
            store = db.get(Store, qr.store_id) if qr else None
            return store.name if store else DEFAULT_STORE_NAME

    def summary(self, store_id: str) -> dict[str, Any]:
        with Session(self.engine) as db:
            qr_ids = list(db.scalars(select(QrCode.id).where(QrCode.store_id == store_id)))
            qrcode_count = len(qr_ids)
            scan_count = (
                db.scalar(select(func.count()).select_from(Visit).where(Visit.qr_id.in_(qr_ids)))
                or 0
            )
            copy_count = (
                db.scalar(
                    select(func.count())
                    .select_from(Visit)
                    .where(Visit.qr_id.in_(qr_ids), Visit.copied_review_id.is_not(None))
                )
                or 0
            )
            store_review_count = (
                db.scalar(
                    select(func.count()).select_from(Review).where(Review.store_id == store_id)
                )
                or 0
            )
            fallback_review_count = (
                db.scalar(select(func.count()).select_from(Review).where(Review.fallback.is_(True)))
                or 0
            )
            return {
                "qrcodeCount": qrcode_count,
                "scanCount": scan_count,
                "copyCount": copy_count,
                "copyRate": round(copy_count / scan_count, 4) if scan_count else 0,
                "storeReviewCount": store_review_count,
                "fallbackReviewCount": fallback_review_count,
            }

    def rename_store(self, store_id: str, name: str) -> None:
        cleaned = name.strip()
        if not cleaned:
            raise ValueError("store name cannot be empty")
        with Session(self.engine) as db:
            store = db.get(Store, store_id)
            if store is None:
                raise LookupError("store missing")
            store.name = cleaned
            db.commit()

    def reset_password(self, phone: str, password: str) -> None:
        if len(password) < 10:
            raise ValueError("password must contain at least 10 characters")
        with Session(self.engine) as db:
            account = db.scalar(select(Account).where(Account.phone == phone))
            if account is None:
                account = Account(
                    id="frontdesk-001",
                    phone=phone,
                    password_hash="",
                    store_id=DEFAULT_STORE_ID,
                )
                db.add(account)
            account.password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
            db.commit()

    def export_stats_csv(self, store_id: str) -> str:
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(["营业日", "二维码生成数", "扫码数", "复制数", "复制率", "卖点组合"])
        with Session(self.engine) as db:
            qrcodes = list(db.scalars(select(QrCode).where(QrCode.store_id == store_id)))
            grouped: dict[tuple[str, str], list[str]] = {}
            for qr in qrcodes:
                local = self._aware(qr.created_at).astimezone(SHANGHAI)
                business_date = (local - timedelta(hours=4)).date().isoformat()
                combo = "、".join(selling_point_names(qr.selling_point_ids))
                grouped.setdefault((business_date, combo), []).append(qr.id)
            for (business_date, combo), qr_ids in sorted(grouped.items()):
                scans = (
                    db.scalar(
                        select(func.count()).select_from(Visit).where(Visit.qr_id.in_(qr_ids))
                    )
                    or 0
                )
                copies = (
                    db.scalar(
                        select(func.count())
                        .select_from(Visit)
                        .where(Visit.qr_id.in_(qr_ids), Visit.copied_review_id.is_not(None))
                    )
                    or 0
                )
                writer.writerow(
                    [
                        business_date,
                        len(qr_ids),
                        scans,
                        copies,
                        round(copies / scans, 4) if scans else 0,
                        combo,
                    ]
                )
        return output.getvalue()

    def clear_trial_events(self, store_id: str) -> None:
        with Session(self.engine) as db:
            qr_ids = list(db.scalars(select(QrCode.id).where(QrCode.store_id == store_id)))
            if qr_ids:
                db.execute(delete(ReviewCopyEvent).where(ReviewCopyEvent.store_id == store_id))
                db.execute(delete(Visit).where(Visit.qr_id.in_(qr_ids)))
                db.execute(delete(QrCode).where(QrCode.id.in_(qr_ids)))
            db.commit()

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    @staticmethod
    def _aware(value: datetime) -> datetime:
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
