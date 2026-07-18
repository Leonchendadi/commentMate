"""SQLAlchemy models for the MVP0 production data."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Store(Base):
    __tablename__ = "stores"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="enabled")


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    phone: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.id"))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), unique=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class QrCode(Base):
    __tablename__ = "qrcodes"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.id"), index=True)
    selling_point_ids: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    visit_count: Mapped[int] = mapped_column(Integer, default=0)


class Visit(Base):
    __tablename__ = "visits"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    qr_id: Mapped[str] = mapped_column(ForeignKey("qrcodes.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    candidate_ids: Mapped[list[str]] = mapped_column(JSON)
    copied_review_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    copied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    store_id: Mapped[str | None] = mapped_column(ForeignKey("stores.id"), nullable=True)
    selling_point_ids: Mapped[list[str]] = mapped_column(JSON)
    body: Mapped[str] = mapped_column(Text)
    tone: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ReviewCopyEvent(Base):
    __tablename__ = "review_copy_events"
    __table_args__ = (
        UniqueConstraint("visit_id", "review_id", name="uq_review_copy_event_visit_review"),
        Index("ix_review_copy_events_store_review_id", "store_id", "review_id", "id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    store_id: Mapped[str] = mapped_column(ForeignKey("stores.id"))
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"))
    visit_id: Mapped[str] = mapped_column(ForeignKey("visits.id"))
    copied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ImportBatch(Base):
    __tablename__ = "material_import_batches"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_platform: Mapped[str] = mapped_column(String(20), index=True)
    source_reference_hash: Mapped[str] = mapped_column(String(64), index=True)
    source_hotel: Mapped[str] = mapped_column(String(200))
    parsed_count: Mapped[int] = mapped_column(Integer)
    accepted_count: Mapped[int] = mapped_column(Integer)
    inserted_count: Mapped[int] = mapped_column(Integer)
    exact_duplicate_count: Mapped[int] = mapped_column(Integer)
    near_duplicate_count: Mapped[int] = mapped_column(Integer)
    rejected_count: Mapped[int] = mapped_column(Integer)
    rejection_counts: Mapped[dict[str, int]] = mapped_column(JSON)
    result: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReviewMaterial(Base):
    __tablename__ = "review_materials"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    body: Mapped[str] = mapped_column(Text)
    source_platform: Mapped[str] = mapped_column(String(20), index=True)
    source_hotel: Mapped[str] = mapped_column(String(200))
    exact_fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    similarity_fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    import_batch_id: Mapped[str] = mapped_column(ForeignKey("material_import_batches.id"))
    export_batch_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    exported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
