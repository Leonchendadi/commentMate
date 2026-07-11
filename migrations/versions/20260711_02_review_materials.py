"""Create review material staging tables."""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260711_02"
down_revision: str | None = "20260711_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "material_import_batches",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("source_platform", sa.String(length=20), nullable=False),
        sa.Column("source_reference_hash", sa.String(length=64), nullable=False),
        sa.Column("source_hotel", sa.String(length=200), nullable=False),
        sa.Column("parsed_count", sa.Integer(), nullable=False),
        sa.Column("accepted_count", sa.Integer(), nullable=False),
        sa.Column("inserted_count", sa.Integer(), nullable=False),
        sa.Column("exact_duplicate_count", sa.Integer(), nullable=False),
        sa.Column("near_duplicate_count", sa.Integer(), nullable=False),
        sa.Column("rejected_count", sa.Integer(), nullable=False),
        sa.Column("rejection_counts", sa.JSON(), nullable=False),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_material_import_batches_source_platform",
        "material_import_batches",
        ["source_platform"],
    )
    op.create_index(
        "ix_material_import_batches_source_reference_hash",
        "material_import_batches",
        ["source_reference_hash"],
    )
    op.create_table(
        "review_materials",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("source_platform", sa.String(length=20), nullable=False),
        sa.Column("source_hotel", sa.String(length=200), nullable=False),
        sa.Column("exact_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("similarity_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("import_batch_id", sa.String(length=64), nullable=False),
        sa.Column("export_batch_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("exported_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["import_batch_id"], ["material_import_batches.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_review_materials_source_platform", "review_materials", ["source_platform"])
    op.create_index("ix_review_materials_exact_fingerprint", "review_materials", ["exact_fingerprint"], unique=True)
    op.create_index("ix_review_materials_similarity_fingerprint", "review_materials", ["similarity_fingerprint"])
    op.create_index("ix_review_materials_status", "review_materials", ["status"])
    op.create_index("ix_review_materials_export_batch_id", "review_materials", ["export_batch_id"])


def downgrade() -> None:
    op.drop_table("review_materials")
    op.drop_table("material_import_batches")
