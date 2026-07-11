"""Create the MVP0 schema."""

from typing import Sequence

from alembic import op

from commentmate.db.models import Base

revision: str = "20260711_01"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    for table_name in (
        "stores",
        "accounts",
        "login_sessions",
        "qrcodes",
        "visits",
        "reviews",
    ):
        Base.metadata.tables[table_name].create(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    for table_name in (
        "reviews",
        "visits",
        "qrcodes",
        "login_sessions",
        "accounts",
        "stores",
    ):
        Base.metadata.tables[table_name].drop(bind=bind)
