"""Synthetic authority persistence only. No provider calls, browser effects or real grants."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from job_apply_pro.domain.application_authorization import (
    ApplicationAuthorityContext,
    ApplicationAuthorizationRequest,
    ApplicationStepPlan,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.storage.application_authorization_context import (
    answer_pin,
    current_source_fingerprint,
    scope_fingerprints,
)
from job_apply_pro.storage.application_authorization_repository import (
    ApplicationAuthorizationConflictError,
    ApplicationAuthorizationRepository,
)
from job_apply_pro.storage.database import Base
from job_apply_pro.storage.knowledge_repository import CandidateKnowledgeRepository
from job_apply_pro.storage.models import (
    ApplicationAnswerRow,
    ApplicationAuthorizationRow,
    ApplicationRow,
    BrowserSessionRow,
    CandidateProfileRow,
    JobDiscoverySnapshotRow,
    JobRow,
)
from linkedin_saved_source_fixtures import CaptureFixture
from test_field_execution import _fixture_service
from test_greenhouse_discovery_import import profile

FixtureData = tuple[
    ApplicationAuthorizationRepository, ApplicationAuthorityContext, sessionmaker[Session]
]


@pytest.fixture
def fixture(
    tmp_path: Path,
) -> Iterator[
    tuple[ApplicationAuthorizationRepository, ApplicationAuthorityContext, sessionmaker[Session]]
]:
    engine = create_engine(f"sqlite:///{(tmp_path / 'authority.sqlite').as_posix()}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    field_service, _, _ = _fixture_service()
    cipher = field_service._cipher
    with sessions() as session:
        capture = CaptureFixture(session, profile(session))
        application = session.scalar(
            select(ApplicationRow).where(ApplicationRow.workflow_id == capture.run.workflow_id)
        )
        assert application
        candidate = session.get(CandidateProfileRow, application.profile_id)
        assert candidate
        candidate.status = "ACTIVE"
        source_review = capture.service.preview_source(capture.run_id)
        job = session.get(JobRow, application.job_id)
        assert job
        job.source = "linkedin-reviewed"
        job.external_id = source_review.external_id
        job.title, job.employer, job.location = (
            source_review.title,
            source_review.employer,
            source_review.location,
        )
        job.source_url = source_review.source_url
        job.description_hash = source_review.description_hash
        session.add(
            JobDiscoverySnapshotRow(
                job_id=application.job_id,
                review_fingerprint=source_review.content_fingerprint,
                review_json=source_review.model_dump(mode="json"),
                created_at=utc_now(),
            )
        )
        browser = session.get(BrowserSessionRow, capture.session_id)
        assert browser
        browser.last_observation_json = {
            "authority_context": {
                "browser_context_id": "a" * 43,
                "account_context_fingerprint": "b" * 64,
                "current_url_fingerprint": "7" * 64,
            }
        }
        session.commit()
        original = field_service._answers.get_application_answer("answer-1")
        assert original
        answer = original.model_copy(
            update={
                "application_id": application.id,
                "profile_id": application.profile_id,
                "job_id": application.job_id,
            }
        )
        CandidateKnowledgeRepository(session).add_application_answer(answer)
        row = session.get(ApplicationAnswerRow, answer.id)
        assert row
        pins = (answer_pin(row, cipher),)
        readiness, evidence = scope_fingerprints(
            session, application.profile_id, application.id, application.job_id, pins, None
        )
        context = ApplicationAuthorityContext(
            application_id=application.id,
            profile_id=application.profile_id,
            workflow_id=application.workflow_id,
            job_id=application.job_id,
            run_id=capture.run_id,
            browser_session_id=capture.session_id,
            portal="LINKEDIN",
            profile_name="synthetic",
            engine="chromium",
            origin="https://www.linkedin.com",
            browser_context_id="a" * 43,
            account_context_fingerprint="b" * 64,
            current_url_fingerprint="7" * 64,
            source_fingerprint=current_source_fingerprint(session, cipher, application.job_id),
            readiness_fingerprint=readiness,
            evidence_fingerprint=evidence,
            answers=pins,
        )
    yield ApplicationAuthorizationRepository(sessions, cipher), context, sessions
    engine.dispose()


def request(
    context: ApplicationAuthorityContext, **updates: object
) -> ApplicationAuthorizationRequest:
    return ApplicationAuthorizationRequest.model_validate(
        {
            "expected_context_fingerprint": context.fingerprint,
            "expires_at": utc_now() + timedelta(hours=1),
            "confirmation_phrase": "AUTHORIZE THIS APPLICATION",
            **updates,
        }
    )


def plan(
    context: ApplicationAuthorityContext, key: str = "email", **updates: object
) -> ApplicationStepPlan:
    answer = context.answers[0]
    return ApplicationStepPlan.model_validate(
        {
            "action": "FIELD",
            "page_fingerprint": "d" * 32,
            "plan_fingerprint": "e" * 64,
            "control_key": key,
            "answer_id": answer.answer_id,
            "answer_revision": answer.revision,
            "answer_fingerprint": answer.content_fingerprint,
            "binding_fingerprint": "f" * 64,
            **updates,
        }
    )


def test_grant_and_exact_step_survive_new_repository(fixture: FixtureData) -> None:
    repo, context, sessions = fixture
    grant = repo.create(context, request(context), utc_now())
    admitted = repo.admit(grant.id, 1, context, plan(context), utc_now())
    assert repo.get(grant.id) == grant
    claimed = repo.claim(admitted.id, context, utc_now())
    assert claimed.state == "DISPATCHING"
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.claim(admitted.id, context, utc_now())
    done = repo.finish(admitted.id, "VERIFIED", utc_now(), "1" * 64)
    assert done.state == "VERIFIED"
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.finish(admitted.id, "VERIFIED", utc_now(), "1" * 64)
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.admit(grant.id, 1, context, plan(context), utc_now())
    next_step = repo.admit(grant.id, 1, context, plan(context, "phone"), utc_now())
    assert next_step.sequence == 2
    with sessions() as session:
        row = session.get(ApplicationAuthorizationRow, grant.id)
        assert row and row.encrypted_payload.startswith("jap:v1:")
        assert "email" not in row.encrypted_payload


@pytest.mark.parametrize(
    "field",
    [
        "profile_id",
        "run_id",
        "browser_session_id",
        "account_context_fingerprint",
        "browser_context_id",
        "source_fingerprint",
        "readiness_fingerprint",
        "evidence_fingerprint",
    ],
)
def test_changed_scope_never_admits(fixture: FixtureData, field: str) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    changed = context.model_copy(update={field: "x"})
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.admit(grant.id, 1, changed, plan(context), utc_now())
    assert repo.list_steps(grant.id) == []


@pytest.mark.parametrize(
    "mutation", ["value", "revision", "status", "permission", "canonical", "browser", "source"]
)
def test_stale_caller_cannot_hide_changed_database(fixture: FixtureData, mutation: str) -> None:
    repo, context, sessions = fixture
    grant = repo.create(context, request(context), utc_now())
    with sessions() as session:
        answer = session.get(ApplicationAnswerRow, context.answers[0].answer_id)
        assert answer
        if mutation == "value":
            answer.encrypted_value = repo._cipher.encrypt_bytes(
                b"changed", context=f"application-answer:{answer.id}:value"
            )
        if mutation == "revision":
            answer.revision += 1
        if mutation == "status":
            answer.status = "DRAFTED"
        if mutation == "permission":
            answer.reuse_permission = "PROFILE_ONLY"
        if mutation == "canonical":
            answer.canonical_field = "other"
        if mutation == "browser":
            browser = session.get(BrowserSessionRow, context.browser_session_id)
            assert browser
            browser.last_observation_json = {"authority_context": {"browser_context_id": "changed"}}
        if mutation == "source":
            source = session.get(JobDiscoverySnapshotRow, context.job_id)
            assert source
            source.review_json = {"fixture": "changed source"}
        session.commit()
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.admit(grant.id, 1, context, plan(context), utc_now())


@pytest.mark.parametrize("status", ["ADMITTED", "DISPATCHING", "UNCERTAIN"])
def test_new_grant_cannot_bypass_unresolved_prior_effect(fixture: FixtureData, status: str) -> None:
    repo, context, _ = fixture
    one = repo.create(context, request(context), utc_now())
    step = repo.admit(one.id, 1, context, plan(context), utc_now())
    if status != "ADMITTED":
        repo.claim(step.id, context, utc_now())
    if status == "UNCERTAIN":
        repo.finish(step.id, "UNCERTAIN", utc_now())
    repo.retire(one.id, 1, "REVOKED", utc_now())
    two = repo.create(context, request(context), utc_now())
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.admit(two.id, 1, context, plan(context, "phone"), utc_now())


def test_revocation_fences_admitted_but_unclaimed_effect(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    step = repo.admit(grant.id, 1, context, plan(context), utc_now())
    revoked = repo.retire(grant.id, 1, "REVOKED", utc_now())
    assert revoked.revision == 2
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.claim(step.id, context, utc_now())
    assert repo.list_steps(grant.id)[0].state == "ADMITTED"


def test_concurrent_admission_gets_exactly_one_effect(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    barrier = Barrier(2)

    def admit(key: str) -> str:
        barrier.wait()
        try:
            repo.admit(grant.id, 1, context, plan(context, key), utc_now())
            return "admitted"
        except ApplicationAuthorizationConflictError:
            return "blocked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(admit, ["email", "phone"])) == ["admitted", "blocked"]


@pytest.mark.parametrize(
    "updates",
    [{"expires_at": utc_now() + timedelta(days=8)}, {"expected_context_fingerprint": "0" * 64}],
)
def test_unreviewed_or_overlong_grant_is_rejected(
    fixture: FixtureData, updates: dict[str, object]
) -> None:
    repo, context, _ = fixture
    with pytest.raises(ValidationError):
        repo.create(context, request(context, **updates), utc_now())


def test_expired_grant_never_admits(fixture: FixtureData) -> None:
    repo, context, _ = fixture
    grant = repo.create(context, request(context), utc_now())
    with pytest.raises(ApplicationAuthorizationConflictError):
        repo.admit(grant.id, 1, context, plan(context), grant.request.expires_at)


def test_final_submission_cannot_be_encoded_as_an_authorized_step(fixture: FixtureData) -> None:
    _, context, _ = fixture
    with pytest.raises(ValidationError):
        plan(context, action="SUBMIT")
    with pytest.raises(ValidationError):
        request(context, final_submission="ALLOW")
