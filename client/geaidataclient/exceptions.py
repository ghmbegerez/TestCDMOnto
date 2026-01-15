"""GEAI Data Platform exceptions."""

from typing import Any


class GEAIError(Exception):
    """Base exception for GEAI Data Platform."""

    def __init__(self, message: str, details: dict[str, Any] | None = None):
        self.message = message
        self.details = details or {}
        super().__init__(message)


class ValidationError(GEAIError):
    """Validation error for invalid input data."""

    pass


class AuthenticationError(GEAIError):
    """Authentication error when API key is invalid or missing."""

    pass


class AuthorizationError(GEAIError):
    """Authorization error when user lacks permissions."""

    pass


class NotFoundError(GEAIError):
    """Resource not found error."""

    def __init__(self, resource_type: str, resource_id: str):
        super().__init__(
            f"{resource_type} not found: {resource_id}",
            {"resource_type": resource_type, "resource_id": resource_id},
        )


class ConflictError(GEAIError):
    """Conflict error when resource already exists."""

    pass


class ConnectionError(GEAIError):
    """Connection error when unable to reach external system."""

    pass


class TimeoutError(GEAIError):
    """Timeout error for long-running operations."""

    pass


class RateLimitError(GEAIError):
    """Rate limit exceeded error."""

    def __init__(self, retry_after: int | None = None):
        super().__init__(
            "Rate limit exceeded",
            {"retry_after": retry_after},
        )
        self.retry_after = retry_after


class DataQualityError(GEAIError):
    """Data quality check failure."""

    def __init__(self, message: str, failed_checks: list[dict[str, Any]]):
        super().__init__(message, {"failed_checks": failed_checks})
        self.failed_checks = failed_checks


class RunError(GEAIError):
    """Pipeline run error."""

    def __init__(self, run_id: str, message: str, logs: list[str] | None = None):
        super().__init__(message, {"run_id": run_id, "logs": logs})
        self.run_id = run_id
        self.logs = logs or []


class SchemaError(GEAIError):
    """Schema mismatch or validation error."""

    pass


class SLAViolationError(GEAIError):
    """SLA policy violation error."""

    def __init__(
        self,
        dataset_id: str,
        freshness_target: str,
        actual_freshness: str,
    ):
        super().__init__(
            f"SLA violation: dataset {dataset_id} freshness {actual_freshness} exceeds target {freshness_target}",
            {
                "dataset_id": dataset_id,
                "freshness_target": freshness_target,
                "actual_freshness": actual_freshness,
            },
        )
