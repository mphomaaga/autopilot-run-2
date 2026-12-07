"""The error format: every contract error is {"detail": ..., "code": ...}."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.schemas import ErrorCode


class AppError(Exception):
    """A rule failure with an HTTP status and a code from `ErrorCode` (docs/api.yaml)."""

    def __init__(self, status_code: int, code: ErrorCode | str, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.code = ErrorCode(code).value  # an unknown code is a programming error
        self.detail = detail


def error_response(status_code: int, code: str, detail: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail, "code": code})


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.detail)


def _first_error_detail(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "Invalid request."
    first = errors[0]
    loc = [str(part) for part in first.get("loc", ())]
    # Drop where the value came from; keep "body" alone when the whole body is wrong.
    if len(loc) > 1 and loc[0] in {"body", "query", "path", "header", "cookie"}:
        loc = loc[1:]
    field = ".".join(loc) or "request"
    return f"{field}: {first.get('msg', 'Invalid value')}"


async def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return error_response(422, ErrorCode.VALIDATION_ERROR.value, _first_error_detail(exc))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
