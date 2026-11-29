"""CAS persistence. Binding changes invalidate pinned policies; no browser calls."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from job_apply_pro.domain.search_policy import (
    ProviderAccountBinding,
    SearchConfiguration,
    SearchPolicy,
    SearchPolicyReference,
    StoredAccountBinding,
    StoredSearchPolicy,
    exact_origin,
)
from job_apply_pro.storage.models import CandidateSearchPolicyRow, ProviderAccountBindingRow
from job_apply_pro.storage.recurring_workflow_repository import (
    RecurringWorkflowConflictError,
    RecurringWorkflowRepository,
)


class SearchPolicyRepository(RecurringWorkflowRepository):
    @staticmethod
    def binding(row: ProviderAccountBindingRow) -> StoredAccountBinding:
        value = ProviderAccountBinding.model_validate(row.binding_json)
        if str(value.id) != row.id or str(value.profile_id) != row.profile_id:
            raise RecurringWorkflowConflictError("Binding scope changed")
        return StoredAccountBinding(binding=value, revision=row.revision)

    @staticmethod
    def policy(row: CandidateSearchPolicyRow) -> StoredSearchPolicy:
        value = SearchPolicy.model_validate(row.policy_json)
        if (str(value.id), str(value.profile_id), str(value.account_binding_id)) != (
            row.id,
            row.profile_id,
            row.account_binding_id,
        ):
            raise RecurringWorkflowConflictError("Search scope changed")
        return StoredSearchPolicy(policy=value, revision=row.revision)

    def save_binding(
        self, value: ProviderAccountBinding, expected_revision: int
    ) -> StoredAccountBinding:
        with self._transaction() as session:
            self._require_profile(session, value.profile_id)
            row = session.get(ProviderAccountBindingRow, str(value.id))
            if row is None:
                if expected_revision != 0:
                    raise RecurringWorkflowConflictError("Binding changed")
                row = ProviderAccountBindingRow(
                    id=str(value.id),
                    profile_id=str(value.profile_id),
                    revision=1,
                    binding_json=value.model_dump(mode="json"),
                )
                session.add(row)
            else:
                if row.profile_id != str(value.profile_id) or row.revision != expected_revision:
                    raise RecurringWorkflowConflictError("Binding changed")
                row.revision += 1
                row.binding_json = value.model_dump(mode="json")
            result = self.binding(row)
        return result

    def _validate_policy(self, session: Session, value: SearchPolicy) -> StoredAccountBinding:
        row = session.get(ProviderAccountBindingRow, str(value.account_binding_id))
        if row is None:
            raise ValueError("Account binding not found")
        stored = self.binding(row)
        binding = stored.binding
        if (
            binding.profile_id != value.profile_id
            or binding.portal != value.portal
            or stored.revision != value.account_binding_revision
        ):
            raise RecurringWorkflowConflictError("Account binding scope or revision changed")
        if (
            value.saved_search_url
            and exact_origin(value.saved_search_url) not in binding.allowed_origins
        ):
            raise ValueError("Saved search origin is outside account binding")
        if (
            value.greenhouse_board_token
            and "https://boards-api.greenhouse.io" not in binding.allowed_origins
        ):
            raise ValueError("Greenhouse API origin must be explicitly bound")
        return stored

    def save_policy(self, value: SearchPolicy, expected_revision: int) -> StoredSearchPolicy:
        with self._transaction() as session:
            self._require_profile(session, value.profile_id)
            self._validate_policy(session, value)
            row = session.get(CandidateSearchPolicyRow, str(value.id))
            if row is None:
                if expected_revision != 0:
                    raise RecurringWorkflowConflictError("Search policy changed")
                row = CandidateSearchPolicyRow(
                    id=str(value.id),
                    profile_id=str(value.profile_id),
                    account_binding_id=str(value.account_binding_id),
                    revision=1,
                    policy_json=value.model_dump(mode="json"),
                )
                session.add(row)
            else:
                if row.profile_id != str(value.profile_id) or row.revision != expected_revision:
                    raise RecurringWorkflowConflictError("Search policy changed")
                row.revision += 1
                row.account_binding_id = str(value.account_binding_id)
                row.policy_json = value.model_dump(mode="json")
            result = self.policy(row)
        return result

    def configuration(self, profile_id: UUID) -> SearchConfiguration:
        with self._session_factory() as session:
            self._require_profile(session, profile_id)
            return SearchConfiguration(
                bindings=[
                    self.binding(row)
                    for row in session.scalars(
                        select(ProviderAccountBindingRow)
                        .where(ProviderAccountBindingRow.profile_id == str(profile_id))
                        .order_by(ProviderAccountBindingRow.id)
                    )
                ],
                policies=[
                    self.policy(row)
                    for row in session.scalars(
                        select(CandidateSearchPolicyRow)
                        .where(CandidateSearchPolicyRow.profile_id == str(profile_id))
                        .order_by(CandidateSearchPolicyRow.id)
                    )
                ],
            )

    def resolve(
        self, profile_id: UUID, reference: SearchPolicyReference
    ) -> tuple[StoredSearchPolicy, StoredAccountBinding]:
        with self._session_factory() as session:
            self._require_profile(session, profile_id)
            row = session.get(CandidateSearchPolicyRow, str(reference.policy_id))
            if (
                row is None
                or row.profile_id != str(profile_id)
                or row.revision != reference.revision
            ):
                raise RecurringWorkflowConflictError("Pinned search policy changed")
            policy = self.policy(row)
            binding = self._validate_policy(session, policy.policy)
            if not policy.policy.enabled or not binding.binding.enabled:
                raise RecurringWorkflowConflictError("Search policy or binding is paused")
            return policy, binding
