"""Alembic migration environment for ClaimFlow."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import make_url

# Register all SQLAlchemy models.
import app.models

from app.core.config import settings
from app.db.base import Base
from app.db.session import create_database_engine
from app.db.migration_rendering import render_item


config = context.config


if config.config_file_name is not None:
    fileConfig(
        config.config_file_name,
        disable_existing_loggers=False,
    )


target_metadata = Base.metadata

database_url = settings.database_url

is_sqlite = (
    make_url(database_url).get_backend_name()
    == "sqlite"
)


def run_migrations_offline() -> None:
    """Generate migration SQL without opening a connection."""

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={
            "paramstyle": "named",
        },
        compare_type=True,
        render_item=render_item,
        render_as_batch=is_sqlite,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Execute migrations using the shared database engine."""

    migration_engine = create_database_engine(
        database_url
    )

    try:
        with migration_engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                render_item=render_item,
                render_as_batch=is_sqlite,
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        migration_engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
