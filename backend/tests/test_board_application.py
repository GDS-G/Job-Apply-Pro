"""Synthetic complete readiness, durable opening, and exact non-final launch tests."""

from pathlib import Path
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session, sessionmaker

from board_saved_source_fixtures import BoardCaptureFixture
from job_apply_pro.browser.native_board_launch import (
    build_launch_action,
    launch_control,
    validate_launch_action,
    verify_application_started,
)
from job_apply_pro.domain.board_application import BoardApplicationApproval
from job_apply_pro.domain.browser import BrowserAuthorityContext, BrowserHeading, BrowserObservation
from job_apply_pro.domain.portals import PortalKind, SupervisedPortalRunSnapshot
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.portals.board_adapters import BoardAdapter
from job_apply_pro.services.board_application import BoardApplicationService
from job_apply_pro.services.browser_runtime import BrowserRuntimeService
from job_apply_pro.services.employer_handoff import EmployerHandoffService
from job_apply_pro.services.external_effects import ExternalEffectService
from job_apply_pro.storage.employer_handoff_repository import EmployerHandoffRepository
from job_apply_pro.storage.external_effect_repository import ExternalEffectRepository
from test_board_adapters import URLS, control, observation
from test_job_readiness import Fixture


def launch_page(portal: PortalKind = PortalKind.DICE) -> BrowserObservation:
    label = "Apply now" if portal is PortalKind.INDEED else "Easy Apply"
    if portal in {PortalKind.MONSTER, PortalKind.CAREERBUILDER, PortalKind.ZIPRECRUITER}:
        label = "Apply"
    return observation(
        portal,
        page_fingerprint="a" * 32,
        controls=[control("apply", label)],
        authority_context=BrowserAuthorityContext(
            browser_context_id="a" * 43,
            account_context_fingerprint="b" * 64,
            current_url_fingerprint="c" * 64,
        ),
    )


@pytest.mark.parametrize("portal", URLS)
def test_same_board_launch_preserves_canonical_query_identity(portal: PortalKind) -> None:
    page = launch_page(portal)
    job = BoardAdapter(portal).identify_job(URLS[portal])
    action = build_launch_action(page, job)
    validate_launch_action(action, page, "apply")
    after = page.model_copy(
        update={
            "page_fingerprint": "b" * 32,
            "headings": [BrowserHeading(level=1, text="Application")],
            "controls": [
                control("email", "Email", tag="input", input_type="email"),
                control("next", "Next"),
            ],
        }
    )
    assert verify_application_started(page, after, action.verification)
    variants: list[dict[str, Any]] = [
        {
            "url": "https://unrecognized.example/application",
            "origin": "https://unrecognized.example",
        },
        {"page_fingerprint": page.page_fingerprint},
        {"authority_context": None},
        {
            "authority_context": BrowserAuthorityContext(
                browser_context_id="a" * 43,
                account_context_fingerprint="f" * 64,
                current_url_fingerprint="c" * 64,
            )
        },
        {
            "authority_context": BrowserAuthorityContext(
                browser_context_id="z" * 43,
                account_context_fingerprint="b" * 64,
                current_url_fingerprint="c" * 64,
            )
        },
        {"modals": ["Accept terms"]},
        {"headings": [BrowserHeading(level=1, text="Security check")]},
        {"controls": [control("submit", "Submit application")]},
        {"controls": [control("signature", "I agree", tag="input", legal_attestation=True)]},
    ]
    for changes in variants:
        assert not verify_application_started(
            page, after.model_copy(update=changes), action.verification
        )


@pytest.mark.parametrize(
    "label", ["1-click apply", "one-click apply", "Submit application", "Send application"]
)
def test_final_controls_never_launch(label: str) -> None:
    page = observation(PortalKind.ZIPRECRUITER, controls=[control("final", label)])
    with pytest.raises(ValueError):
        launch_control(page, BoardAdapter(PortalKind.ZIPRECRUITER).identify_job(page.url))


@pytest.mark.parametrize(
    "damage", ["duplicate", "legal", "private_link", "challenge", "unrelated_form"]
)
def test_ambiguous_or_unsafe_launch_is_closed(damage: str) -> None:
    page = launch_page()
    c = page.controls[0]
    cases: dict[str, dict[str, Any]] = {
        "duplicate": {"controls": [c, c.model_copy(update={"control_key": "other"})]},
        "legal": {"controls": [c.model_copy(update={"legal_attestation": True})]},
        "private_link": {
            "controls": [
                control(
                    "apply",
                    "Apply",
                    tag="a",
                    href="https://employer.example/apply?token=secret",
                    resolved_href="https://employer.example/apply?token=secret",
                )
            ]
        },
        "challenge": {"headings": [BrowserHeading(level=1, text="Sign in")]},
        "unrelated_form": {"url": "https://www.dice.com/application"},
    }
    changes = cases[damage]
    with pytest.raises(ValueError):
        launch_control(
            page.model_copy(update=changes), BoardAdapter(PortalKind.DICE).identify_job(page.url)
        )


class LaunchFixture:
    def __init__(self, session: Session, path: Path) -> None:
        self.ready = Fixture(session, path)
        self.capture = BoardCaptureFixture(session, self.ready.profile_id, PortalKind.DICE)
        self.capture.page = self.capture.page.model_copy(
            update={
                "controls": launch_page().controls,
                "observed_at": utc_now(),
                "authority_context": BrowserAuthorityContext(
                    browser_context_id="a" * 43,
                    account_context_fingerprint="b" * 64,
                    current_url_fingerprint="c" * 64,
                ),
            }
        )
        self.capture.capture()
        imported = self.capture.service.import_job(self.capture.run_id, self.capture.command())
        assert imported.application and imported.workflow
        self.ready.application_id = imported.application.id
        self.ready.ready_to_select()
        self.ready.service.approve_resume(self.ready.selection())
        self.browser = Mock(spec=BrowserRuntimeService)
        self.supervised = Mock(wraps=self.capture.supervised)
        self.supervised.list_runs.return_value = []
        self.browser.list_sessions.return_value = []
        self.original = self.capture.snapshot()
        self.browser.get_session.return_value = self.original
        self.browser.observe.return_value = self.original
        self.new_run = self.capture.run.model_copy(
            update={
                "id": str(uuid4()),
                "workflow_id": imported.workflow.workflow_id,
                "browser_session_id": str(uuid4()),
            }
        )
        self.new_session = self.original.model_copy(
            update={"id": self.new_run.browser_session_id, "workflow_id": self.new_run.workflow_id}
        )
        self.supervised.stop = Mock()

        def start(*args: object) -> SupervisedPortalRunSnapshot:
            self.browser.observe.return_value = self.new_session
            return self.new_run

        self.supervised.start_reviewed_board = Mock(side_effect=start)
        original_get = self.supervised.get
        self.supervised.get = Mock(
            side_effect=lambda id: self.new_run if id == self.new_run.id else original_get(id)
        )
        saved = self.ready.service.snapshot(self.ready.application_id).source
        assert saved
        self.supervised.review_employer_source = Mock(
            return_value={
                k: getattr(saved, k)
                for k in (
                    "external_id",
                    "title",
                    "employer",
                    "location",
                    "description",
                    "source_url",
                )
            }
        )
        source = EmployerHandoffService(
            EmployerHandoffRepository(session, self.ready.cipher),
            self.ready.service,
            self.ready.knowledge,
            self.browser,
            self.supervised,
            self.ready.cipher,
        )
        sessions = sessionmaker(bind=session.get_bind(), expire_on_commit=False)
        self.effects = ExternalEffectService(ExternalEffectRepository(sessions), self.ready.cipher)
        self.service = BoardApplicationService(
            self.ready.service, source, self.browser, self.supervised, self.effects
        )


def test_open_claim_is_committed_before_stop_and_preserves_capture(
    session: Session, tmp_path: Path
) -> None:
    f = LaunchFixture(session, tmp_path)
    preview = f.service.preview(f.ready.application_id)
    f.supervised.stop.side_effect = lambda _: (
        (_ for _ in ()).throw(AssertionError())
        if not f.effects.has_unresolved_subject("board_launch", f.ready.application_id)
        else None
    )
    result = f.service.execute(
        f.ready.application_id,
        BoardApplicationApproval(
            expected_review_fingerprint=preview.review_fingerprint,
            confirmation_phrase="OPEN REVIEWED SAVED BOARD APPLICATION",
        ),
    )
    assert result.workflow_id == preview.context.workflow_id
    assert result.workflow_id != preview.context.source_workflow_id
    command = f.supervised.start_reviewed_board.call_args.args[0]
    assert str(command.start_url) == preview.job.canonical_url
    assert command.profile_name == "synthetic" and command.allowed_origins == []
    assert f.capture.run.workflow_id == preview.context.source_workflow_id
    with pytest.raises(RuntimeError):
        f.service._open(preview)
    assert f.supervised.start_reviewed_board.call_count == 1


def test_lost_open_response_is_fenced_durably(session: Session, tmp_path: Path) -> None:
    f = LaunchFixture(session, tmp_path)
    preview = f.service.preview(f.ready.application_id)
    f.supervised.start_reviewed_board.side_effect = RuntimeError("worker response lost")
    with pytest.raises(RuntimeError):
        f.service._open(preview)
    assert f.effects.has_unresolved_subject("board_launch", f.ready.application_id)
    with pytest.raises(ValueError):
        f.service.preview(f.ready.application_id)
    assert f.supervised.start_reviewed_board.call_count == 1


@pytest.mark.parametrize(
    "damage", ["account", "page", "document", "readiness", "profile", "source", "orphan"]
)
def test_stale_exact_review_never_stops_source(
    session: Session, tmp_path: Path, damage: str
) -> None:
    f = LaunchFixture(session, tmp_path)
    preview = f.service.preview(f.ready.application_id)
    assert f.original.observation and f.original.observation.authority_context
    if damage == "account":
        auth = f.original.observation.authority_context.model_copy(
            update={"account_context_fingerprint": "f" * 64}
        )
        f.browser.observe.return_value = f.original.model_copy(
            update={
                "observation": f.original.observation.model_copy(update={"authority_context": auth})
            }
        )
    elif damage == "page":
        f.browser.observe.return_value = f.original.model_copy(
            update={
                "observation": f.original.observation.model_copy(
                    update={"page_fingerprint": "f" * 32}
                )
            }
        )
    elif damage == "document":
        version = f.ready.knowledge.get_version_record(f.ready.version_id)
        assert version
        stored = Path(version.storage_path).resolve()
        assert tmp_path.resolve() in stored.parents
        stored.unlink()
    elif damage == "readiness":
        f.ready.requirements(["MANDATORY", "MANDATORY"])
    elif damage == "profile":
        f.browser.observe.return_value = f.original.model_copy(update={"profile_name": "other"})
    elif damage == "source":
        f.supervised.review_employer_source.return_value = {}
    elif damage == "orphan":
        f.browser.list_sessions.return_value = [f.new_session]
    with pytest.raises((ValueError, RuntimeError)):
        f.service.execute(
            f.ready.application_id,
            BoardApplicationApproval(
                expected_review_fingerprint=preview.review_fingerprint,
                confirmation_phrase="OPEN REVIEWED SAVED BOARD APPLICATION",
            ),
        )
    f.supervised.stop.assert_not_called()
    f.supervised.start_reviewed_board.assert_not_called()
