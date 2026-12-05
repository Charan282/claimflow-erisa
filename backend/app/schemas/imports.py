"""Safe API representations of import records."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ImportRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dataset_type: str
    filename: str
    imported_by: int
    status: str
    total_rows: int
    inserted_rows: int
    updated_rows: int
    skipped_rows: int
    rejected_rows: int
    started_at: datetime
    completed_at: datetime | None


class ImportIssueResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    import_run_id: int
    row_number: int | None
    error_code: str
    message: str
    severity: str
    resolution_status: str
    created_at: datetime
