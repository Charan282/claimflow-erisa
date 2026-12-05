"""Custom type rendering for Alembic migrations."""

from app.db.types import UTCDateTime


def render_item(type_, obj, autogen_context):
    """Render custom application types as stable SQL types."""

    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime()"

    # Delegate all other objects to Alembic's default renderer.
    return False
