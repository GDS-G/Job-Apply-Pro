"""Encrypted candidate-scoped one-use search admission and capture provenance."""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.domain.search_execution import (
    SearchExecutionRecord,
    SearchExecutionState,
    SearchSessionScope,
)
from job_apply_pro.domain.search_policy import SearchPolicyReference
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.storage.models import (
    CandidateProfileRow,
    CandidateSearchExecutionRow,
    CandidateSearchPolicyRow,
)
from job_apply_pro.storage.recurring_workflow_repository import RecurringWorkflowConflictError
from job_apply_pro.storage.search_policy_repository import SearchPolicyRepository

_TRANSITIONS = {
    SearchExecutionState.PREPARED: {SearchExecutionState.OPENING},
    SearchExecutionState.OPENING: {
        SearchExecutionState.AWAITING_ACCOUNT,
        SearchExecutionState.UNCERTAIN,
        SearchExecutionState.HELD,
    },
    SearchExecutionState.AWAITING_ACCOUNT: {
        SearchExecutionState.AWAITING_ACCOUNT,
        SearchExecutionState.CAPTURING,
        SearchExecutionState.HELD,
    },
    SearchExecutionState.CAPTURING: {SearchExecutionState.COMPLETED, SearchExecutionState.HELD},
}


class SearchExecutionRepository(SearchPolicyRepository):
    def __init__(
        self,
        session_factory: Callable[[], Session],
        cipher: SensitiveDataCipher,
        runtime_epoch: str,
    ):
        super().__init__(session_factory)
        self.cipher = cipher
        self.runtime_epoch = runtime_epoch

    def _decode(self, row: CandidateSearchExecutionRow) -> SearchExecutionRecord:
        value = SearchExecutionRecord.model_validate(
            self.cipher.decrypt_json(row.encrypted_payload, context=f"search-execution:{row.id}:v1")
        )
        if (
            str(value.id) != row.id
            or str(value.profile_id) != row.profile_id
            or str(value.scope.policy.policy.id) != row.policy_id
            or value.scope.policy.revision != row.policy_revision
            or value.scope.workflow_id != row.workflow_id
            or str(value.scope.browser_session_id) != row.browser_session_id
            or value.state.value != row.state
            or value.revision != row.revision
            or value.created_at != row.created_at.replace(tzinfo=UTC)
            or value.updated_at != row.updated_at.replace(tzinfo=UTC)
        ):
            raise RecurringWorkflowConflictError("Search execution integrity failed")
        return value

    def _encode(self, value: SearchExecutionRecord) -> str:
        if len(value.model_dump_json().encode("utf-8")) > 2_000_000:
            raise RecurringWorkflowConflictError("Search capture exceeds storage budget")
        return self.cipher.encrypt_json(
            value.model_dump(mode="json"), context=f"search-execution:{value.id}:v1"
        )

    def _pins(self, session: Session, value: SearchExecutionRecord) -> None:
        self._require_profile(session, value.profile_id)
        candidate = session.get(CandidateProfileRow, str(value.profile_id))
        if candidate is None or candidate.status != "ACTIVE":
            raise RecurringWorkflowConflictError("Candidate is not active for search execution")
        row = session.get(CandidateSearchPolicyRow, str(value.scope.policy.policy.id))
        if row is None or self.policy(row) != value.scope.policy:
            raise RecurringWorkflowConflictError("Pinned search policy changed")
        if self._validate_policy(session, value.scope.policy.policy) != value.scope.account:
            raise RecurringWorkflowConflictError("Pinned search account changed")
        if value.runtime_epoch != self.runtime_epoch:
            raise RecurringWorkflowConflictError(
                "Search review belongs to a prior runtime; review anew"
            )

    def get(self, profile_id: UUID, execution_id: UUID) -> SearchExecutionRecord:
        with self._session_factory() as session:
            row = session.get(CandidateSearchExecutionRow, str(execution_id))
            if row is None or row.profile_id != str(profile_id):
                raise LookupError("Search execution was not found")
            return self._decode(row)

    def list_executions(self, profile_id: UUID) -> list[SearchExecutionRecord]:
        with self._session_factory() as session:
            self._require_profile(session, profile_id)
            rows = session.scalars(
                select(CandidateSearchExecutionRow)
                .where(CandidateSearchExecutionRow.profile_id == str(profile_id))
                .order_by(CandidateSearchExecutionRow.created_at.desc())
                .limit(50)
            )
            return [self._decode(row) for row in rows]

    def create(self, value: SearchExecutionRecord) -> None:
        if value.revision != 1 or value.state != SearchExecutionState.PREPARED:
            raise ValueError("Search execution must start with review")
        with self._transaction() as session:
            self._pins(session, value)
            # A lost launch response is not permission to open another browser.
            for row in session.scalars(
                select(CandidateSearchExecutionRow).where(
                    CandidateSearchExecutionRow.profile_id == str(value.profile_id),
                    CandidateSearchExecutionRow.state.in_(["OPENING", "CAPTURING", "UNCERTAIN"]),
                )
            ):
                prior = self._decode(row)
                if prior.scope.account.binding.id == value.scope.account.binding.id:
                    raise RecurringWorkflowConflictError("Prior search outcome needs inspection")
            session.add(
                CandidateSearchExecutionRow(
                    id=str(value.id),
                    profile_id=str(value.profile_id),
                    policy_id=str(value.scope.policy.policy.id),
                    policy_revision=value.scope.policy.revision,
                    workflow_id=value.scope.workflow_id,
                    browser_session_id=str(value.scope.browser_session_id),
                    state=value.state.value,
                    revision=value.revision,
                    encrypted_payload=self._encode(value),
                    created_at=value.created_at,
                    updated_at=value.updated_at,
                )
            )

    def replace(
        self, before: SearchExecutionRecord, after: SearchExecutionRecord
    ) -> SearchExecutionRecord:
        if (
            after.id != before.id
            or after.scope != before.scope
            or after.profile_id != before.profile_id
            or after.runtime_epoch != before.runtime_epoch
            or after.revision != before.revision + 1
            or after.state not in _TRANSITIONS.get(before.state, set())
        ):
            raise RecurringWorkflowConflictError("Search transition is not permitted")
        with self._transaction() as session:
            row = session.get(CandidateSearchExecutionRow, str(before.id))
            if row is None or self._decode(row) != before:
                raise RecurringWorkflowConflictError(
                    "Search admission was already consumed or changed"
                )
            if after.state not in {SearchExecutionState.HELD, SearchExecutionState.UNCERTAIN}:
                self._pins(session, after)
            row.state = after.state.value
            row.revision = after.revision
            row.encrypted_payload = self._encode(after)
            row.updated_at = after.updated_at
        return after

    def validate_search_session(self, scope: SearchSessionScope) -> None:
        with self._session_factory() as session:
            row = session.get(CandidateSearchExecutionRow, str(scope.execution_id))
            if row is None:
                raise RecurringWorkflowConflictError("Saved search admission is absent")
            value = self._decode(row)
            self._pins(session, value)
            if (
                value.scope != scope
                or value.state != SearchExecutionState.OPENING
                or value.expires_at <= datetime.now(UTC)
            ):
                raise RecurringWorkflowConflictError(
                    "Saved search admission expired or was consumed"
                )

    def require_current(self, value: SearchExecutionRecord) -> None:
        self.resolve(
            value.profile_id,
            SearchPolicyReference(
                policy_id=value.scope.policy.policy.id, revision=value.scope.policy.revision
            ),
        )
        with self._session_factory() as session:
            self._pins(session, value)
