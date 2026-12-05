import pytest

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Integer,
    JSON,
    String,
    Text,
)

from app.db.migration_rendering import render_item
from app.db.types import UTCDateTime


def test_utc_datetime_renders_as_standard_datetime():
    result = render_item(
        "type",
        UTCDateTime(),
        None,
    )

    assert result == "sa.DateTime()"


@pytest.mark.parametrize(
    "sql_type",
    [
        Integer(),
        String(100),
        Text(),
        Boolean(),
        Date(),
        DateTime(),
        JSON(),
    ],
)
def test_standard_types_use_default_renderer(sql_type):
    result = render_item(
        "type",
        sql_type,
        None,
    )

    assert result is False


def test_non_type_objects_use_default_renderer():
    result = render_item(
        "column",
        UTCDateTime(),
        None,
    )

    assert result is False
