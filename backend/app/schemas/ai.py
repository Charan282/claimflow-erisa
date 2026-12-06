"""Request and response contracts for advisory AI."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class DashboardNarrativeRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )

    start_date: date | None = None
    end_date: date | None = None

    account_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    payer_name: str | None = Field(
        default=None,
        min_length=1,
        max_length=300,
    )


class AIResponse(BaseModel):
    task: str
    content: str
    model: str
    generated_at: datetime
    advisory_only: bool = True
    disclaimer: str = (
        "AI-generated advisory content. "
        "Verify all facts against the claim records "
        "before taking action."
    )
