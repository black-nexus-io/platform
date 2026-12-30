"""Alembic environment for the active BLACK NEXUS persistence model."""

from logging.config import fileConfig
from typing import Literal

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.schema import SchemaItem

from app.config import get_settings
from app.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))
target_metadata = Base.metadata

# Tables created by the pre-platform schema remain in the database for lineage
# and retention. They are intentionally excluded from autogenerate so that a
# future migration cannot propose dropping them just because they are no
# longer part of the active ORM domain.
RETAINED_HISTORICAL_TABLES = {
    "vendors",
    "review_cases",
    "review_case_status_migration_backup",
    "documents",
    "processing_jobs",
    "checklist_templates",
    "checklist_items",
    "audit_events",
    "dossier_reports",
    "dossier_findings",
    "document_text_blocks",
}


def include_object(
    object_: SchemaItem,
    name: str | None,
    type_: Literal["schema", "table", "column", "index", "unique_constraint", "foreign_key_constraint", "check_constraint"],
    reflected: bool,
    compare_to: SchemaItem | None,
) -> bool:
    if type_ == "table" and reflected and name in RETAINED_HISTORICAL_TABLES:
        return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            include_object=include_object,
        )
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
