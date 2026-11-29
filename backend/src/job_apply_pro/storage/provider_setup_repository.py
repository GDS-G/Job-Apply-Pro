"""Candidate validation through the repository boundary."""

from collections.abc import Callable
from uuid import UUID

from sqlalchemy.orm import Session

from job_apply_pro.storage.models import CandidateProfileRow


class ProviderSetupRepository:
    def __init__(self, session_factory: Callable[[], Session]):
        self.session_factory = session_factory

    def require_available(self, profile_id: UUID) -> None:
        with self.session_factory() as session:
            candidate = session.get(CandidateProfileRow, str(profile_id))
            if candidate is None or candidate.status not in {"DRAFT", "ACTIVE"}:
                raise ValueError(
                    "An existing draft or active candidate is required for provider sign-in"
                )
