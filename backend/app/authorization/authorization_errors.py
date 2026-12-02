from app.core.exceptions import AppError


class PolicyDenied(AppError):
    """Raised by authorize() when a policy denies access.

    Status is 403 by default; a policy may override it with `deny_status`
    (e.g. task completion is a business-rule failure -> 422).
    """

    status_code = 403
    default_message = "You do not have permission to perform this action"

    def __init__(self, message: str | None = None, status_code: int | None = None):
        super().__init__(message)
        if status_code:
            self.status_code = status_code


class PolicyConfigError(RuntimeError):
    pass
