"""Create copy-driven review rotation state."""

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260718_01"
down_revision: str | None = "20260711_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("reviews", recreate="always") as batch_op:
        batch_op.add_column(
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            )
        )

    op.create_table(
        "review_copy_events",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            autoincrement=True,
            nullable=False,
        ),
        sa.Column("store_id", sa.String(length=64), nullable=False),
        sa.Column("review_id", sa.String(length=64), nullable=False),
        sa.Column("visit_id", sa.String(length=64), nullable=False),
        sa.Column(
            "copied_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"]),
        sa.ForeignKeyConstraint(["review_id"], ["reviews.id"]),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("visit_id", "review_id", name="uq_review_copy_event_visit_review"),
    )
    op.create_index(
        "ix_review_copy_events_store_review_id",
        "review_copy_events",
        ["store_id", "review_id", "id"],
    )


def downgrade() -> None:
    op.drop_index("ix_review_copy_events_store_review_id", table_name="review_copy_events")
    op.drop_table("review_copy_events")
    with op.batch_alter_table("reviews", recreate="always") as batch_op:
        batch_op.drop_column("created_at")
