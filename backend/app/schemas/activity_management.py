"""Request and response contracts for activity management."""

from datetime import date

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.core.enums import ActivityType
from app.db.types import utc_now


class ActivityInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    activity_date: date
    activity_type: ActivityType
    note: str = Field(
        min_length=1,
        max_length=10000,
    )

    @field_validator("activity_date")
    @classmethod
    def validate_activity_date(cls, value: date) -> date:
        if value > utc_now().date():
            raise ValueError(
                "Activity date cannot be in the future"
            )

        return value

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Invalid activity note")

        return value


class CreateActivityRequest(ActivityInput):
    pass


class CorrectActivityRequest(ActivityInput):
    reason: str = Field(
        min_length=1,
        max_length=2000,
    )

    expected_correction_id: int | None = Field(
        gt=0,
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        if not value.strip() or "\x00" in value:
            raise ValueError("Invalid correction reason")

        return value


class ActivityCreatedResponse(BaseModel):
    activity_id: int
    claim_id: int


class ActivityCorrectedResponse(BaseModel):
    activity_id: int
    claim_id: int
    correction_id: int
