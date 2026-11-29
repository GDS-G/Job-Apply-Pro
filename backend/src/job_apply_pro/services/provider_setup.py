"""One-use, process-local reviews for a visible, manual-only provider browser."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from threading import RLock
from uuid import UUID, uuid4

from job_apply_pro.domain.browser import BrowserSessionSnapshot
from job_apply_pro.domain.provider_setup import (
    ProviderSetupApproval,
    ProviderSetupCommand,
    ProviderSetupReview,
    ProviderSetupScope,
)
from job_apply_pro.services.browser_runtime import BrowserRuntimeService
from job_apply_pro.storage.provider_setup_repository import ProviderSetupRepository

_REVIEWS: dict[UUID, ProviderSetupReview] = {}
_LOCK = RLock()


def invalidate_provider_setup_reviews() -> None:
    with _LOCK:
        _REVIEWS.clear()


class ProviderSetupService:
    def __init__(self, repository: ProviderSetupRepository, browser: BrowserRuntimeService):
        self.repository, self.browser = repository, browser
        self.reviews = _REVIEWS
        self.admitted: ProviderSetupScope | None = None
        self.lock = _LOCK

    def invalidate(self) -> None:
        with self.lock:
            self.reviews.clear()
            self.admitted = None

    def preview(self, profile_id: UUID, command: ProviderSetupCommand) -> ProviderSetupReview:
        with self.lock:
            self.repository.require_available(profile_id)
            now = datetime.now(UTC)
            for key in [key for key, value in self.reviews.items() if value.expires_at <= now]:
                del self.reviews[key]
            if len(self.reviews) >= 100:
                raise ValueError("Too many pending provider reviews")
            scope = ProviderSetupScope(
                profile_id=profile_id, provider=command.provider, browser_session_id=uuid4()
            )
            review = ProviderSetupReview(
                id=uuid4(),
                scope=scope,
                profile_name=scope.profile_name,
                start_url=scope.start_url,
                allowed_origins=scope.allowed_origins,
                expires_at=now + timedelta(minutes=5),
                review_fingerprint=hashlib.sha256(
                    (scope.model_dump_json() + secrets.token_urlsafe(32)).encode()
                ).hexdigest(),
            )
            self.reviews[review.id] = review
            return review

    def validate_provider_setup(self, scope: ProviderSetupScope) -> None:
        if self.admitted != scope:
            raise ValueError("Dedicated provider admission is required")
        self.repository.require_available(scope.profile_id)

    def open(
        self, profile_id: UUID, review_id: UUID, approval: ProviderSetupApproval
    ) -> BrowserSessionSnapshot:
        with self.lock:
            review = self.reviews.pop(review_id, None)
            if (
                review is None
                or review.scope.profile_id != profile_id
                or review.review_fingerprint != approval.expected_review_fingerprint
                or review.expires_at <= datetime.now(UTC)
            ):
                raise ValueError("Provider sign-in review expired or changed")
            self.admitted = review.scope
            try:
                return self.browser.create_provider_setup(review.scope, self)
            finally:
                self.admitted = None

    def sessions(
        self, profile_id: UUID, command: ProviderSetupCommand
    ) -> list[BrowserSessionSnapshot]:
        self.repository.require_available(profile_id)
        scope = ProviderSetupScope(
            profile_id=profile_id, provider=command.provider, browser_session_id=uuid4()
        )
        return self.browser.list_sessions(scope.workflow_id)

    def close(self, profile_id: UUID, session_id: UUID) -> BrowserSessionSnapshot:
        session = self.browser.get_session(str(session_id))
        if not session.workflow_id.startswith(f"provider-setup:{profile_id}:"):
            raise ValueError("Provider session belongs to another candidate")
        return self.browser.close_provider_setup(str(session_id))
