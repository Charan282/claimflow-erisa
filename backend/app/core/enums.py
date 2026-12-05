
from enum import StrEnum


class DatasetType(StrEnum):
    ACCOUNTS = "accounts"
    CLAIMS = "claims"
    PAYMENTS = "payments"
    ACTIVITIES = "activities"


class ImportStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_ISSUES = "completed_with_issues"
    FAILED = "failed"


class IssueSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class IssueResolutionStatus(StrEnum):
    UNRESOLVED = "unresolved"
    RESOLVED = "resolved"




class ClaimStatus(StrEnum):
    NEW = "New"
    IN_REVIEW = "In Review"
    APPEALED = "Appealed"
    PAID = "Paid"
    DENIED_FINAL = "Denied - Final"


class ActivityType(StrEnum):
    CALL = "Call"
    EMAIL = "Email"
    CHAT = "Chat"
    NOTE = "Note"
