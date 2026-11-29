import asyncio
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from job_apply_pro import __version__
from job_apply_pro.api.recurring_search_runtime import (
    RecurringSearchWorker,
    run_recurring_search_worker,
)
from job_apply_pro.api.router import api_router
from job_apply_pro.api.routes.ai import get_media_cleanup_service
from job_apply_pro.api.routes.browser import (
    recover_browser_external_effects,
    shutdown_browser_worker,
)
from job_apply_pro.api.routes.core import get_cipher
from job_apply_pro.api.scheduled_application_runtime import create_scheduled_application_worker
from job_apply_pro.api.scheduled_step_runtime import create_scheduled_worker, polling_control
from job_apply_pro.config import get_settings
from job_apply_pro.restore_admission import assert_runtime_admission, runtime_access
from job_apply_pro.services.media_cleanup import run_media_cleanup_worker
from job_apply_pro.services.provider_setup import invalidate_provider_setup_reviews
from job_apply_pro.services.scheduled_application_worker import run_scheduled_application_worker
from job_apply_pro.services.scheduled_step_worker import run_scheduled_step_worker
from job_apply_pro.storage.database import SessionFactory
from job_apply_pro.storage.models import ErrorRecordRow


def _record_server_error(request: Request, classification: str, status_code: int) -> None:
    route = request.scope.get("route")
    route_template = getattr(route, "path", "unmatched")
    try:
        with SessionFactory() as session:
            session.add(
                ErrorRecordRow(
                    id=str(uuid4()),
                    workflow_id=None,
                    classification=classification,
                    component="api",
                    action=request.method,
                    sanitized_context_json={
                        "route_template": route_template,
                        "status_code": status_code,
                    },
                    retry_count=0,
                    created_at=datetime.now(UTC),
                )
            )
            session.commit()
    except Exception:
        # Telemetry must never hide or replace the original application failure.
        return


def create_app() -> FastAPI:
    settings = get_settings()
    assert_runtime_admission(settings)

    @asynccontextmanager
    async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
        with runtime_access(settings):
            recover_browser_external_effects(get_cipher())
            stop = asyncio.Event()
            cleanup_task = asyncio.create_task(
                run_media_cleanup_worker(lambda: get_media_cleanup_service(get_cipher()), stop)
            )
            polling_control.stop()
            scheduled_task = asyncio.create_task(
                run_scheduled_step_worker(create_scheduled_worker(), stop)
            )
            application_worker = create_scheduled_application_worker()
            scheduled_application_task = asyncio.create_task(
                run_scheduled_application_worker(application_worker, stop)
            )
            search_worker = RecurringSearchWorker()
            recurring_search_task = asyncio.create_task(
                run_recurring_search_worker(search_worker, stop)
            )
            try:
                yield
            finally:
                polling_control.stop()
                application_worker.stop()
                search_worker.stop()
                invalidate_provider_setup_reviews()
                stop.set()
                await recurring_search_task
                await scheduled_application_task
                await scheduled_task
                await cleanup_task
                shutdown_browser_worker()

    application = FastAPI(
        title="Job Apply Pro Local API",
        version=__version__,
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Job-Apply-Pro-Token"],
    )

    @application.exception_handler(RequestValidationError)
    async def sanitize_request_validation(
        _request: Request, _error: RequestValidationError
    ) -> JSONResponse:
        # Pydantic errors can contain whole input objects, arbitrary field names,
        # bytes and custom exception context. Do not reflect or log any of them.
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "detail": "Request validation failed; check required fields and supported values"
            },
        )

    @application.middleware("http")
    async def authenticate_local_api(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        configured_token = settings.api_token
        public_paths = {
            "/api/v1/health",
            "/api/v1/communications/oauth/callback",
        }
        is_protected = (
            request.url.path.startswith("/api/v1/") and request.url.path not in public_paths
        )
        if configured_token is not None and is_protected:
            provided_token = request.headers.get("X-Job-Apply-Pro-Token", "")
            if not secrets.compare_digest(provided_token, configured_token.get_secret_value()):
                return JSONResponse(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    content={"detail": "Local API authentication failed"},
                )
        try:
            response = await call_next(request)
        except Exception:
            _record_server_error(request, "UNHANDLED_EXCEPTION", 500)
            raise
        if response.status_code >= 500:
            _record_server_error(request, "HTTP_SERVER_ERROR", response.status_code)
        return response

    application.include_router(api_router)
    return application


app = create_app()
