from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_fresh_database_upgrades_through_material_migration(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")

    inspector = inspect(create_engine(database_url))
    tables = set(inspector.get_table_names())
    assert {"reviews", "material_import_batches", "review_materials"} <= tables
    assert "review_copy_events" in tables
    assert "created_at" in {column["name"] for column in inspector.get_columns("reviews")}
    assert {"visit_id", "review_id"} in [
        set(constraint["column_names"])
        for constraint in inspector.get_unique_constraints("review_copy_events")
    ]

    command.downgrade(config, "20260711_02")

    downgraded = inspect(create_engine(database_url))
    assert "review_copy_events" not in downgraded.get_table_names()
    assert "created_at" not in {column["name"] for column in downgraded.get_columns("reviews")}
