from typing import Optional


class AssessmentError(Exception):
    """Base typed domain error with stable error code and run status mapping."""
    error_code: str = "internal_error"
    run_status: str = "failed"
    http_status: int = 500

    def __init__(self, message: str, *, details: Optional[dict] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ValidationBudgetError(AssessmentError):
    error_code = "budget_rejected"
    run_status = "failed"
    http_status = 422


class ProviderTimeoutError(AssessmentError):
    error_code = "provider_timeout"
    run_status = "timed_out"
    http_status = 504


class TransientProviderError(AssessmentError):
    error_code = "transient_provider_error"
    run_status = "failed"
    http_status = 503


class ProviderClientError(AssessmentError):
    error_code = "provider_client_error"
    run_status = "failed"
    http_status = 502


class OutputValidationError(AssessmentError):
    error_code = "invalid_model_output"
    run_status = "failed"
    http_status = 502


class StepLimitReachedError(AssessmentError):
    error_code = "step_limit_reached"
    run_status = "limit_reached"
    http_status = 200


class ToolNotAllowedError(AssessmentError):
    error_code = "tool_not_allowed"
    run_status = "failed"
    http_status = 400


class AuthenticationError(AssessmentError):
    error_code = "unauthorized"
    run_status = "failed"
    http_status = 401


class ForbiddenError(AssessmentError):
    error_code = "forbidden"
    run_status = "failed"
    http_status = 403
