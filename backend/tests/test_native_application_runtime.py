"""Observe real fixture markup without application-only data-page-type attributes."""

from collections.abc import Generator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from pydantic import AnyHttpUrl
from sqlalchemy.orm import Session

from job_apply_pro.browser.client import BrowserWorkerClient
from job_apply_pro.domain.browser import BrowserSessionCreate
from job_apply_pro.services.application_observation import infer_application_page_type
from test_browser_runtime import _create_workflow, _service


@contextmanager
def native_page(body: str) -> Generator[str]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            del format, args

        def do_GET(self) -> None:
            content = ("<!doctype html><html><body>" + body + "</body></html>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/application"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize(
    "body, expected",
    [
        (
            '<h1>Personal Information</h1><label>Email <input type="email" required></label>'
            '<button type="button">Continue</button>',
            "APPLICATION_FORM",
        ),
        (
            '<h1>Upload resume</h1><label>Resume <input type="file" required></label>'
            '<button type="button">Continue</button>',
            "DOCUMENT_UPLOAD",
        ),
        (
            "<h1>Additional questions</h1>"
            "<label>Why this role? <textarea required></textarea></label>"
            '<button type="button">Next</button>',
            "QUESTIONNAIRE",
        ),
        (
            "<h1>Review your application</h1><p>Review the saved details above.</p>"
            '<button type="button">Submit application</button>',
            "SUBMISSION_REVIEW",
        ),
        (
            "<h1>Application submitted</h1><p>Thank you for your interest.</p>",
            "UNKNOWN",
        ),
        (
            '<h1>Personal Information</h1><label>Email <input type="email"></label>'
            '<button type="button">Continue</button><button type="button">Continue</button>',
            "UNKNOWN",
        ),
    ],
)
def test_real_markup_without_fixture_tags_is_conservatively_recognized(
    session: Session, tmp_path: Path, body: str, expected: str
) -> None:
    worker = BrowserWorkerClient(timeout_seconds=75)
    service = _service(session, tmp_path, worker)
    try:
        with native_page(body) as url:
            captured = service.create_session(
                BrowserSessionCreate(
                    workflow_id=_create_workflow(session),
                    start_url=AnyHttpUrl(url),
                    profile_name="native-markup-fixture",
                )
            )
            observation = captured.observation
            assert observation is not None
            assert observation.page_type == "UNKNOWN"
            assert infer_application_page_type(observation) == expected
            assert captured.action_count == 0
    finally:
        worker.close()
