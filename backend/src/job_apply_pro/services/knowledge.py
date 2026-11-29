from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import date
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from job_apply_pro.ai.registry import AIRegistryError
from job_apply_pro.documents.claims import propose_claims
from job_apply_pro.documents.extractors import (
    DocumentIngestionOptions,
    extract_document,
)
from job_apply_pro.documents.generator import render_tailored_document
from job_apply_pro.domain.ai import (
    AIGatewayRequest,
    AIGatewayResponse,
    AIRerankRequest,
    AIRerankResult,
    AITaskType,
    DataClassification,
)
from job_apply_pro.domain.applications import (
    ApplicationAnswer,
    ApplicationAnswerDraftRequest,
    ApplicationAnswerKind,
    ApplicationAnswerPromotion,
    ApplicationAnswerRecord,
    ApplicationAnswerReview,
    ApplicationAnswerSource,
    ApplicationAnswerStatus,
    SubmittedDocumentCapture,
    SubmittedDocumentEvidence,
)
from job_apply_pro.domain.candidate import CandidateBackup, ContactDetails
from job_apply_pro.domain.job_discovery import REVIEWED_SOURCES
from job_apply_pro.domain.jobs import JobRequirement
from job_apply_pro.domain.knowledge import (
    AnswerLibraryCreate,
    AnswerLibraryEntry,
    AnswerLibraryRecord,
    AnswerLibraryRevision,
    AnswerLibraryUpdate,
    CandidateClaim,
    CandidateDocument,
    CandidateDocumentVersion,
    CandidateDocumentVersionRecord,
    CandidateKnowledgeSnapshot,
    ClaimPermittedUse,
    ClaimReview,
    ClaimType,
    ClaimVerificationStatus,
    DocumentExtraction,
    DocumentGenerationAudit,
    DocumentImportResult,
    DocumentKind,
    DocumentRecommendation,
    DocumentSelectionApproval,
    DocumentSelectionAudit,
    DocumentSelectionPreview,
    DocumentSelectionRequest,
    EvidenceSource,
    ExperienceSummary,
    RetrievalChunkRecord,
    RetrievalQuery,
    RetrievalResult,
    TailoredDocumentApproval,
    TailoredDocumentPreview,
    TailoredDocumentRequest,
    TailoredDocumentResult,
    TailoredDocumentSection,
    TailoringRankingMode,
)
from job_apply_pro.domain.workflow import utc_now
from job_apply_pro.security.encryption import SensitiveDataCipher
from job_apply_pro.services.ai import AIGatewayError
from job_apply_pro.storage.repository_contracts import (
    ApplicationRepositoryProtocol,
    CandidateKnowledgeRepositoryProtocol,
    CandidateRepositoryProtocol,
    JobRepositoryProtocol,
)

TOKEN_PATTERN = re.compile(r"[a-z0-9][a-z0-9+#.-]{1,50}", re.IGNORECASE)
TAILORING_STOP_WORDS = {
    "and",
    "the",
    "with",
    "for",
    "from",
    "into",
    "that",
    "this",
    "required",
    "preferred",
    "experience",
    "position",
    "role",
}
VECTOR_DIMENSIONS = 64


class CandidateKnowledgeError(RuntimeError):
    pass


class CandidateKnowledgeConflictError(CandidateKnowledgeError):
    pass


class TailoringReranker(Protocol):
    def rerank(self, request: AIRerankRequest) -> list[AIRerankResult]: ...

    def invoke(self, request: AIGatewayRequest) -> AIGatewayResponse: ...


def _public_version(record: CandidateDocumentVersionRecord) -> CandidateDocumentVersion:
    return CandidateDocumentVersion.model_validate(record.model_dump())


def _month_index(value: date) -> int:
    return value.year * 12 + value.month - 1


class CandidateKnowledgeService:
    def __init__(
        self,
        repository: CandidateKnowledgeRepositoryProtocol,
        candidates: CandidateRepositoryProtocol,
        jobs: JobRepositoryProtocol,
        applications: ApplicationRepositoryProtocol,
        cipher: SensitiveDataCipher,
        *,
        document_data_dir: Path,
        document_max_bytes: int,
        document_ingestion_options: DocumentIngestionOptions | None = None,
        ai_gateway: TailoringReranker | None = None,
    ) -> None:
        self._repository = repository
        self._candidates = candidates
        self._jobs = jobs
        self._applications = applications
        self._cipher = cipher
        self._document_data_dir = document_data_dir.resolve()
        self._document_max_bytes = document_max_bytes
        self._document_ingestion_options = document_ingestion_options or DocumentIngestionOptions()
        self._ai_gateway = ai_gateway

    def import_document(
        self,
        profile_id: str,
        *,
        file_name: str,
        data: bytes,
        kind: DocumentKind,
        display_name: str,
        variant_label: str,
        job_family_tags: list[str],
        is_primary: bool,
    ) -> DocumentImportResult:
        self._profile(profile_id)
        if not data:
            raise CandidateKnowledgeError("Imported document is empty")
        if len(data) > self._document_max_bytes:
            raise CandidateKnowledgeError(
                f"Imported document exceeds the {self._document_max_bytes}-byte limit"
            )
        safe_name = Path(file_name).name
        if not safe_name or safe_name != file_name:
            raise CandidateKnowledgeError("Document filename must not contain a path")
        media_type, extraction = extract_document(
            safe_name, data, options=self._document_ingestion_options
        )
        now = utc_now()
        document_id = str(uuid4())
        version_id = str(uuid4())
        evidence_id = str(uuid4())
        sha256 = hashlib.sha256(data).hexdigest()
        document = CandidateDocument(
            id=document_id,
            profile_id=profile_id,
            kind=kind,
            display_name=display_name,
            variant_label=variant_label,
            job_family_tags=sorted(
                {" ".join(tag.strip().casefold().split()) for tag in job_family_tags if tag.strip()}
            ),
            is_primary=is_primary,
            archived=False,
            created_at=now,
        )
        destination = (self._document_data_dir / profile_id / document_id).resolve()
        if not destination.is_relative_to(self._document_data_dir):
            raise CandidateKnowledgeError("Document storage path escaped its approved root")
        destination.mkdir(parents=True, exist_ok=True)
        encrypted_file = self._cipher.encrypt_bytes(data, context=f"document:{version_id}:file")
        storage_path = destination / f"{version_id}.jap"
        temporary_path = destination / f"{version_id}.tmp"
        temporary_path.write_text(encrypted_file, encoding="ascii")
        temporary_path.replace(storage_path)
        version = CandidateDocumentVersionRecord(
            id=version_id,
            document_id=document_id,
            version=1,
            file_name=safe_name,
            media_type=media_type,
            sha256=sha256,
            parser_version=extraction.parser,
            page_count=extraction.page_count,
            character_count=extraction.character_count,
            created_at=now,
            storage_path=str(storage_path),
            encrypted_extraction=self._cipher.encrypt_json(
                extraction.model_dump(mode="json"),
                context=f"document:{version_id}:extraction",
            ),
        )
        evidence = EvidenceSource(
            id=evidence_id,
            profile_id=profile_id,
            document_version_id=version_id,
            source_type="IMPORTED_DOCUMENT",
            source_label=safe_name,
            source_uri=f"document-version:{version_id}",
            content_hash=sha256,
            created_at=now,
        )
        claims = propose_claims(profile_id, evidence_id, extraction)
        try:
            self._repository.add_import_bundle(document, version, evidence, claims)
        except Exception:
            storage_path.unlink(missing_ok=True)
            raise
        return DocumentImportResult(
            document=document,
            version=_public_version(version),
            extraction=extraction,
            proposed_claims=claims,
        )

    def list_documents(self, profile_id: str) -> list[CandidateDocument]:
        self._profile(profile_id)
        return self._repository.list_documents(profile_id)

    def preview_document_selection(
        self,
        command: DocumentSelectionRequest,
        *,
        _reviewed_requirements: list[JobRequirement] | None = None,
    ) -> DocumentSelectionPreview:
        application = self._applications.get(command.application_id)
        if application is None:
            raise LookupError(f"Application {command.application_id} was not found")
        job = self._jobs.get(application.job_id)
        if job is None:
            raise LookupError(f"Job {application.job_id} was not found")
        self._profile(application.profile_id)
        if job.source in REVIEWED_SOURCES and _reviewed_requirements is None:
            raise CandidateKnowledgeConflictError(
                "Use Reviewed Job Readiness to approve source requirements and "
                "qualification before selecting a resume"
            )
        requirements = (
            self._jobs.list_requirements(job.id)
            if _reviewed_requirements is None
            else _reviewed_requirements
        )
        preferred_tags = sorted(
            {
                " ".join(value.casefold().split())
                for value in command.preferred_tags
                if value.strip()
            }
        )
        excluded = set(command.excluded_document_ids)
        target_tokens = self._plain_tokens(
            " ".join(
                [
                    job.title,
                    job.employer,
                    *preferred_tags,
                    *[item.text for item in requirements],
                ]
            )
        )
        title_tokens = self._plain_tokens(job.title)
        recommendations: list[DocumentRecommendation] = []
        for document in self._repository.list_documents(application.profile_id):
            if document.archived or document.kind is not command.kind or document.id in excluded:
                continue
            versions = self._repository.list_versions(document.id)
            if not versions:
                continue
            version = max(versions, key=lambda item: (item.version, item.created_at, item.id))
            extraction = self.get_extraction(version.id)
            metadata_tokens = self._plain_tokens(
                " ".join(
                    [
                        document.display_name,
                        document.variant_label,
                        *document.job_family_tags,
                    ]
                )
            )
            content_tokens = self._plain_tokens(extraction.plain_text)
            evidence_tokens = metadata_tokens | content_tokens
            matched_requirements = [
                item
                for item in requirements
                if (tokens := self._plain_tokens(item.text)) and tokens <= evidence_tokens
            ]
            matched_tags = sorted(
                tag for tag in document.job_family_tags if self._plain_tokens(tag) & target_tokens
            )
            required = [item for item in requirements if item.required]
            required_matches = sum(item in matched_requirements for item in required)
            requirement_coverage = (
                len(matched_requirements) / len(requirements) if requirements else 0.0
            )
            required_coverage = (
                required_matches / len(required) if required else requirement_coverage
            )
            title_overlap = (
                len(title_tokens & evidence_tokens) / len(title_tokens) if title_tokens else 0.0
            )
            preferred_tokens = self._plain_tokens(" ".join(preferred_tags))
            preferred_overlap = (
                len(preferred_tokens & evidence_tokens) / len(preferred_tokens)
                if preferred_tokens
                else 0.0
            )
            tag_overlap = min(1.0, len(matched_tags) / max(1, len(document.job_family_tags)))
            score = min(
                1.0,
                0.35 * required_coverage
                + 0.25 * requirement_coverage
                + 0.2 * title_overlap
                + 0.1 * max(tag_overlap, preferred_overlap)
                + (0.1 if command.prefer_primary and document.is_primary else 0.0),
            )
            reasons: list[str] = []
            if requirements:
                reasons.append(
                    f"Matches {len(matched_requirements)} of {len(requirements)} job requirements"
                )
            if matched_tags:
                reasons.append(f"Matching job-family tags: {', '.join(matched_tags)}")
            if title_overlap:
                reasons.append("Variant evidence overlaps the target job title")
            if preferred_overlap:
                reasons.append("Variant evidence matches the operator's preferred tags")
            if command.prefer_primary and document.is_primary:
                reasons.append("Primary-document preference applied")
            if not reasons:
                reasons.append("No direct target match; manual review is required")
            recommendations.append(
                DocumentRecommendation(
                    document_id=document.id,
                    document_version_id=version.id,
                    display_name=document.display_name,
                    variant_label=document.variant_label,
                    score=round(score, 6),
                    matched_job_family_tags=matched_tags,
                    matched_requirement_ids=[item.id for item in matched_requirements],
                    reasons=reasons,
                    is_primary=document.is_primary,
                )
            )
        recommendations.sort(
            key=lambda item: (
                -item.score,
                item.variant_label.casefold(),
                item.document_id,
            )
        )
        if not recommendations:
            raise CandidateKnowledgeConflictError(
                "No eligible document variants are available for this application"
            )
        payload = {
            "application_id": application.id,
            "profile_id": application.profile_id,
            "job_id": job.id,
            "employer": job.employer,
            "title": job.title,
            "current_document_version_id": application.selected_document_version_id,
            "recommended_document_version_id": recommendations[0].document_version_id,
            "recommendations": [item.model_dump(mode="json") for item in recommendations],
            "criteria": {
                "kind": command.kind.value,
                "preferred_tags": preferred_tags,
                "excluded_document_ids": sorted(excluded),
                "prefer_primary": command.prefer_primary,
            },
        }
        fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return DocumentSelectionPreview.model_validate(
            {key: value for key, value in payload.items() if key != "criteria"}
            | {"review_fingerprint": fingerprint}
        )

    def approve_document_selection(
        self, approval: DocumentSelectionApproval
    ) -> DocumentSelectionAudit:
        request = DocumentSelectionRequest.model_validate(
            approval.model_dump(
                exclude={
                    "document_version_id",
                    "review_fingerprint",
                    "confirmation_phrase",
                }
            )
        )
        preview = self.preview_document_selection(request)
        if approval.review_fingerprint != preview.review_fingerprint:
            raise CandidateKnowledgeConflictError(
                "Document recommendation changed; preview and review again"
            )
        if approval.confirmation_phrase != "SELECT REVIEWED DOCUMENT":
            raise CandidateKnowledgeError("Document selection confirmation phrase is invalid")
        selected = next(
            (
                item
                for item in preview.recommendations
                if item.document_version_id == approval.document_version_id
            ),
            None,
        )
        if selected is None:
            raise CandidateKnowledgeConflictError(
                "Selected document version is not in the reviewed recommendation set"
            )
        criteria: dict[str, object] = {
            "kind": approval.kind.value,
            "preferred_tags": sorted(
                {
                    " ".join(value.casefold().split())
                    for value in approval.preferred_tags
                    if value.strip()
                }
            ),
            "excluded_document_ids": sorted(set(approval.excluded_document_ids)),
            "prefer_primary": approval.prefer_primary,
            "recommended_document_version_id": preview.recommended_document_version_id,
        }
        audit = DocumentSelectionAudit(
            id=str(uuid4()),
            application_id=preview.application_id,
            profile_id=preview.profile_id,
            job_id=preview.job_id,
            document_id=selected.document_id,
            document_version_id=selected.document_version_id,
            score=selected.score,
            review_fingerprint=preview.review_fingerprint,
            criteria=criteria,
            reasons=selected.reasons,
            created_at=utc_now(),
        )
        return self._repository.approve_selection(audit)

    def list_document_selection_audits(self, application_id: str) -> list[DocumentSelectionAudit]:
        if self._applications.get(application_id) is None:
            raise LookupError(f"Application {application_id} was not found")
        return self._repository.list_selection_audits(application_id)

    def preview_tailored_document(
        self, command: TailoredDocumentRequest
    ) -> TailoredDocumentPreview:
        if command.kind not in {DocumentKind.RESUME, DocumentKind.COVER_LETTER}:
            raise CandidateKnowledgeError(
                "Tailored generation supports resume and cover-letter documents"
            )
        application = self._applications.get(command.application_id)
        if application is None:
            raise LookupError(f"Application {command.application_id} was not found")
        job = self._jobs.get(application.job_id)
        if job is None:
            raise LookupError(f"Job {application.job_id} was not found")
        profile = self._profile(application.profile_id)
        contact = ContactDetails.model_validate(
            self._cipher.decrypt_json(
                profile.encrypted_contact,
                context=f"candidate:{profile.profile_id}:contact",
            )
        )
        requirements = self._jobs.list_requirements(job.id)
        claims = [
            claim
            for claim in self._repository.list_claims(profile.profile_id)
            if claim.verification_status is ClaimVerificationStatus.VERIFIED
            and claim.locked
            and claim.superseded_by_id is None
            and claim.permitted_use in {ClaimPermittedUse.APPLICATIONS, ClaimPermittedUse.ANY}
        ]
        target_tokens = self._plain_tokens(
            " ".join([job.title, job.employer, *[item.text for item in requirements]])
        )
        deterministic_ranked = sorted(
            claims,
            key=lambda claim: (
                -len(target_tokens & self._plain_tokens(claim.statement)),
                claim.canonical_key,
                claim.id,
            ),
        )
        ranked = deterministic_ranked
        ranking_method = "DETERMINISTIC_TOKEN_OVERLAP"
        ranking_notice: str | None = None
        if command.ranking_mode is TailoringRankingMode.GOVERNED_AI:
            try:
                if self._ai_gateway is None:
                    raise CandidateKnowledgeError("AI Gateway is not configured")
                results = self._ai_gateway.rerank(
                    AIRerankRequest(
                        query=" ".join(
                            [
                                job.title,
                                job.employer,
                                *[item.text for item in requirements],
                            ]
                        ),
                        documents=[claim.statement for claim in deterministic_ranked],
                        limit=len(deterministic_ranked),
                        profile_id=profile.profile_id,
                        classification=DataClassification.EMPLOYMENT_SENSITIVE,
                        external_consent=command.external_ai_consent,
                    )
                )
                indexes = [item.index for item in results if item.score > 0]
                if (
                    not indexes
                    or len(indexes) != len(set(indexes))
                    or any(index < 0 or index >= len(deterministic_ranked) for index in indexes)
                ):
                    raise CandidateKnowledgeError("AI reranker returned an invalid ranking")
                ranked = [deterministic_ranked[index] for index in indexes]
                ranking_method = "GOVERNED_AI_RERANK"
            except (AIGatewayError, AIRegistryError, CandidateKnowledgeError):
                ranking_method = "DETERMINISTIC_FALLBACK"
                ranking_notice = (
                    "Governed AI ranking was unavailable or rejected; deterministic "
                    "evidence ranking was used."
                )
        selected = [
            claim
            for claim in ranked
            if ranking_method == "GOVERNED_AI_RERANK"
            or target_tokens & self._plain_tokens(claim.statement)
        ][: command.max_claims]
        if not selected:
            raise CandidateKnowledgeConflictError(
                "No locked application-approved claims match the target job"
            )
        selected_tokens = set().union(*(self._plain_tokens(claim.statement) for claim in selected))
        matched_requirements = [
            item for item in requirements if self._plain_tokens(item.text) & selected_tokens
        ]
        missing_required = [
            item.text
            for item in requirements
            if item.required and item.id not in {value.id for value in matched_requirements}
        ]
        contact_lines = [contact.full_name, contact.email]
        contact_lines.extend(value for value in (contact.phone, contact.address) if value)
        if command.kind is DocumentKind.RESUME:
            sections = [
                TailoredDocumentSection(
                    heading=contact.full_name,
                    paragraphs=[
                        " | ".join(contact_lines[1:]),
                        f"Target: {job.title} at {job.employer}",
                    ],
                ),
                TailoredDocumentSection(
                    heading="Verified qualifications",
                    paragraphs=[claim.statement for claim in selected],
                    evidence_claim_ids=[claim.id for claim in selected],
                ),
            ]
        else:
            sections = [
                TailoredDocumentSection(
                    heading=f"Application for {job.title}",
                    paragraphs=[
                        "Dear Hiring Team,",
                        f"I am applying for the {job.title} position at {job.employer}.",
                        "My reviewed candidate profile contains the following verified evidence:",
                        *[claim.statement for claim in selected],
                        "Sincerely,",
                        contact.full_name,
                    ],
                    evidence_claim_ids=[claim.id for claim in selected],
                )
            ]
        payload = {
            "application_id": application.id,
            "profile_id": profile.profile_id,
            "job_id": job.id,
            "kind": command.kind.value,
            "output_format": command.output_format.value,
            "employer": job.employer,
            "title": job.title,
            "variant_label": command.variant_label,
            "template": command.template.value,
            "ranking_mode": command.ranking_mode.value,
            "ranking_method": ranking_method,
            "ranking_notice": ranking_notice,
            "sections": [section.model_dump(mode="json") for section in sections],
            "selected_claim_ids": [claim.id for claim in selected],
            "matched_requirement_ids": [item.id for item in matched_requirements],
            "missing_required_requirements": missing_required,
        }
        fingerprint = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return TailoredDocumentPreview.model_validate(
            {**payload, "review_fingerprint": fingerprint}
        )

    def generate_tailored_document(
        self, approval: TailoredDocumentApproval
    ) -> TailoredDocumentResult:
        preview = self.preview_tailored_document(
            TailoredDocumentRequest.model_validate(
                approval.model_dump(exclude={"review_fingerprint", "confirmation_phrase"})
            )
        )
        if approval.review_fingerprint != preview.review_fingerprint:
            raise CandidateKnowledgeConflictError(
                "Tailored document evidence changed; preview and review again"
            )
        if approval.confirmation_phrase != "APPROVE TAILORED DOCUMENT":
            raise CandidateKnowledgeError("Tailored document confirmation phrase is invalid")
        file_name, data = render_tailored_document(preview)
        media_type, extraction = extract_document(file_name, data)
        now = utc_now()
        document_id = str(uuid4())
        version_id = str(uuid4())
        sha256 = hashlib.sha256(data).hexdigest()
        document = CandidateDocument(
            id=document_id,
            profile_id=preview.profile_id,
            kind=preview.kind,
            display_name=f"{preview.title} - {preview.employer}",
            variant_label=preview.variant_label,
            job_family_tags=sorted(self._plain_tokens(preview.title)),
            is_primary=False,
            archived=False,
            created_at=now,
        )
        destination = (self._document_data_dir / preview.profile_id / document_id).resolve()
        if not destination.is_relative_to(self._document_data_dir):
            raise CandidateKnowledgeError("Generated document path escaped its approved root")
        destination.mkdir(parents=True, exist_ok=True)
        storage_path = destination / f"{version_id}.jap"
        temporary_path = destination / f"{version_id}.tmp"
        temporary_path.write_text(
            self._cipher.encrypt_bytes(data, context=f"document:{version_id}:file"),
            encoding="ascii",
        )
        temporary_path.replace(storage_path)
        version = CandidateDocumentVersionRecord(
            id=version_id,
            document_id=document_id,
            version=1,
            file_name=file_name,
            media_type=media_type,
            sha256=sha256,
            parser_version=f"generated/{extraction.parser}",
            page_count=extraction.page_count,
            character_count=extraction.character_count,
            created_at=now,
            storage_path=str(storage_path),
            encrypted_extraction=self._cipher.encrypt_json(
                extraction.model_dump(mode="json"),
                context=f"document:{version_id}:extraction",
            ),
        )
        evidence = EvidenceSource(
            id=str(uuid4()),
            profile_id=preview.profile_id,
            document_version_id=version_id,
            source_type="GENERATED_FROM_VERIFIED_CLAIMS",
            source_label=file_name,
            source_uri=f"application:{preview.application_id}",
            content_hash=sha256,
            created_at=now,
        )
        audit = DocumentGenerationAudit(
            id=str(uuid4()),
            application_id=preview.application_id,
            profile_id=preview.profile_id,
            job_id=preview.job_id,
            document_version_id=version_id,
            kind=preview.kind,
            output_format=preview.output_format,
            template=preview.template,
            ranking_mode=preview.ranking_mode,
            ranking_method=preview.ranking_method,
            review_fingerprint=preview.review_fingerprint,
            evidence_claim_ids=preview.selected_claim_ids,
            requirement_ids=preview.matched_requirement_ids,
            missing_required_requirements=preview.missing_required_requirements,
            created_at=now,
        )
        try:
            self._repository.add_generated_bundle(document, version, evidence, audit)
        except Exception:
            storage_path.unlink(missing_ok=True)
            raise
        return TailoredDocumentResult(
            preview=preview,
            document=document,
            version=_public_version(version),
            audit=audit,
        )

    def list_generation_audits(self, application_id: str) -> list[DocumentGenerationAudit]:
        if self._applications.get(application_id) is None:
            raise LookupError(f"Application {application_id} was not found")
        return self._repository.list_generation_audits(application_id)

    def capture_submitted_document(
        self, application_id: str, command: SubmittedDocumentCapture
    ) -> SubmittedDocumentEvidence:
        application = self._applications.get(application_id)
        if application is None:
            raise LookupError(f"Application {application_id} was not found")
        version = self._repository.get_version_record(command.document_version_id)
        if version is None:
            raise LookupError(
                f"Candidate document version {command.document_version_id} was not found"
            )
        document = self._repository.get_document(version.document_id)
        if document is None or document.profile_id != application.profile_id:
            raise CandidateKnowledgeConflictError(
                "Submitted document does not belong to the application profile"
            )
        if command.expected_sha256 != version.sha256:
            raise CandidateKnowledgeConflictError(
                "Submitted document hash changed; verify the exact encrypted version again"
            )
        if command.displayed_file_name != version.file_name:
            raise CandidateKnowledgeConflictError(
                "Portal-displayed filename does not match the selected document version"
            )
        if command.confirmation_phrase != "RETAIN SUBMITTED DOCUMENT":
            raise CandidateKnowledgeError("Submitted document confirmation phrase is invalid")
        for existing in self._repository.list_submitted_documents(application_id):
            if (
                existing.document_version_id == version.id
                and existing.role is command.role
                and existing.upload_fingerprint == command.upload_fingerprint
            ):
                return existing
        evidence = SubmittedDocumentEvidence(
            id=str(uuid4()),
            application_id=application_id,
            document_version_id=version.id,
            role=command.role,
            file_name=version.file_name,
            sha256=version.sha256,
            upload_fingerprint=command.upload_fingerprint,
            captured_at=utc_now(),
        )
        return self._repository.add_submitted_document(evidence)

    def list_submitted_documents(self, application_id: str) -> list[SubmittedDocumentEvidence]:
        if self._applications.get(application_id) is None:
            raise LookupError(f"Application {application_id} was not found")
        return self._repository.list_submitted_documents(application_id)

    def list_versions(self, document_id: str) -> list[CandidateDocumentVersion]:
        if self._repository.get_document(document_id) is None:
            raise LookupError(f"Candidate document {document_id} was not found")
        return self._repository.list_versions(document_id)

    def get_extraction(self, version_id: str) -> DocumentExtraction:
        version = self._repository.get_version_record(version_id)
        if version is None:
            raise LookupError(f"Candidate document version {version_id} was not found")
        payload = self._cipher.decrypt_json(
            version.encrypted_extraction,
            context=f"document:{version.id}:extraction",
        )
        return DocumentExtraction.model_validate(payload)

    def get_document_content(self, version_id: str) -> bytes:
        version = self._repository.get_version_record(version_id)
        if version is None:
            raise LookupError(f"Candidate document version {version_id} was not found")
        storage_path = Path(version.storage_path).resolve()
        if not storage_path.is_relative_to(self._document_data_dir):
            raise CandidateKnowledgeError("Document path escaped its approved root")
        return self._cipher.decrypt_bytes(
            storage_path.read_text(encoding="ascii"),
            context=f"document:{version.id}:file",
        )

    def list_claims(self, profile_id: str) -> list[CandidateClaim]:
        self._profile(profile_id)
        return self._repository.list_claims(profile_id)

    def review_claim(self, claim_id: str, review: ClaimReview) -> CandidateClaim:
        claim = self._repository.get_claim(claim_id)
        if claim is None:
            raise LookupError(f"Candidate claim {claim_id} was not found")
        if review.approved:
            conflicts = [
                item
                for item in self._repository.list_claims(claim.profile_id)
                if item.id != claim.id
                and item.canonical_key == claim.canonical_key
                and item.verification_status is ClaimVerificationStatus.VERIFIED
                and item.locked
                and item.superseded_by_id is None
            ]
            if conflicts:
                raise CandidateKnowledgeConflictError(
                    "A locked verified fact already exists for this canonical key"
                )
        now = utc_now()
        updated = claim.model_copy(
            update={
                "statement": review.statement or claim.statement,
                "value": review.value if review.value is not None else claim.value,
                "confidence": (
                    review.confidence if review.confidence is not None else claim.confidence
                ),
                "verification_status": (
                    ClaimVerificationStatus.VERIFIED
                    if review.approved
                    else ClaimVerificationStatus.REJECTED
                ),
                "permitted_use": review.permitted_use or claim.permitted_use,
                "sensitivity": review.sensitivity or claim.sensitivity,
                "locked": review.lock if review.approved else False,
                "updated_at": now,
            }
        )
        saved = self._repository.save_claim(updated)
        if saved.verification_status is ClaimVerificationStatus.VERIFIED and saved.locked:
            self._repository.upsert_chunk(
                self._chunk(
                    source_type="CLAIM",
                    source_id=saved.id,
                    profile_id=saved.profile_id,
                    canonical_key=saved.canonical_key,
                    content=saved.statement,
                    permitted_use=saved.permitted_use,
                    evidence_claim_ids=[saved.id],
                    provenance={
                        "evidence_source_id": saved.evidence_source_id,
                        "source_location": saved.source_location,
                        "verification": saved.verification_status.value,
                    },
                )
            )
        else:
            self._repository.delete_chunk("CLAIM", saved.id)
        return saved

    def calculate_experience(self, profile_id: str) -> list[ExperienceSummary]:
        claims = [
            claim
            for claim in self.list_claims(profile_id)
            if claim.claim_type is ClaimType.EXPERIENCE
            and claim.verification_status is ClaimVerificationStatus.VERIFIED
            and claim.locked
            and claim.start_date is not None
            and claim.end_date is not None
            and claim.superseded_by_id is None
        ]
        grouped: dict[str, list[tuple[int, int, str]]] = {}
        for claim in claims:
            if claim.start_date is None or claim.end_date is None:
                continue
            skill = str(claim.value.get("skill", "general"))
            grouped.setdefault(skill, []).append(
                (_month_index(claim.start_date), _month_index(claim.end_date), claim.id)
            )
        results: list[ExperienceSummary] = []
        for skill, periods in sorted(grouped.items()):
            merged: list[tuple[int, int]] = []
            supporting_ids: list[str] = []
            for start, end, claim_id in sorted(periods):
                supporting_ids.append(claim_id)
                if not merged or start > merged[-1][1] + 1:
                    merged.append((start, end))
                else:
                    prior_start, prior_end = merged[-1]
                    merged[-1] = (prior_start, max(prior_end, end))
            months = sum(end - start + 1 for start, end in merged)
            results.append(
                ExperienceSummary(
                    skill=skill,
                    months=months,
                    years=round(months / 12, 2),
                    supporting_claim_ids=supporting_ids,
                )
            )
        return results

    def add_answer(self, profile_id: str, command: AnswerLibraryCreate) -> AnswerLibraryEntry:
        self._profile(profile_id)
        if command.confirmation_phrase != "SAVE REVIEWED ANSWER":
            raise CandidateKnowledgeError("Answer save confirmation phrase is invalid")
        self._validate_answer_evidence(profile_id, command.evidence_claim_ids)
        answer_id = str(uuid4())
        now = utc_now()
        record = AnswerLibraryRecord(
            id=answer_id,
            revision=1,
            profile_id=profile_id,
            canonical_field=command.canonical_field,
            encrypted_question=self._cipher.encrypt_bytes(
                command.question.encode(), context=f"answer:{answer_id}:question"
            ),
            encrypted_answer=self._cipher.encrypt_bytes(
                command.answer.encode(), context=f"answer:{answer_id}:value"
            ),
            evidence_claim_ids=command.evidence_claim_ids,
            confidence=command.confidence,
            approved=command.approved,
            locked=command.locked,
            reuse_permission=command.reuse_permission,
            provenance={
                **command.provenance,
                "source": "USER_APPROVED_LIBRARY",
                "retrieval_policy": "locked-facts-only",
            },
            created_at=now,
            updated_at=now,
        )
        chunk = (
            self._chunk(
                source_type="ANSWER",
                source_id=record.id,
                profile_id=profile_id,
                canonical_key=record.canonical_field,
                content=f"{command.question}\n{command.answer}",
                permitted_use=record.reuse_permission,
                evidence_claim_ids=record.evidence_claim_ids,
                provenance=record.provenance,
            )
            if record.approved and record.locked
            else None
        )
        self._repository.add_answer(record, chunk)
        return self._public_answer(record)

    def update_answer(self, answer_id: str, command: AnswerLibraryUpdate) -> AnswerLibraryEntry:
        existing = self._repository.get_answer(answer_id)
        if existing is None:
            raise LookupError(f"Answer library entry {answer_id} was not found")
        if command.expected_revision != existing.revision:
            raise CandidateKnowledgeConflictError(
                "Answer changed; refresh and review the latest revision"
            )
        if command.confirmation_phrase != "SAVE REVIEWED ANSWER":
            raise CandidateKnowledgeError("Answer update confirmation phrase is invalid")
        self._validate_answer_evidence(existing.profile_id, command.evidence_claim_ids)
        now = utc_now()
        updated = existing.model_copy(
            update={
                "revision": existing.revision + 1,
                "canonical_field": command.canonical_field,
                "encrypted_question": self._cipher.encrypt_bytes(
                    command.question.encode(), context=f"answer:{answer_id}:question"
                ),
                "encrypted_answer": self._cipher.encrypt_bytes(
                    command.answer.encode(), context=f"answer:{answer_id}:value"
                ),
                "evidence_claim_ids": command.evidence_claim_ids,
                "confidence": command.confidence,
                "approved": command.approved,
                "locked": command.locked,
                "reuse_permission": command.reuse_permission,
                "provenance": {
                    **command.provenance,
                    "source": "USER_REVIEWED_CORRECTION",
                    "previous_revision": existing.revision,
                    "retrieval_policy": "locked-facts-only",
                },
                "updated_at": now,
            }
        )
        chunk = (
            self._chunk(
                source_type="ANSWER",
                source_id=updated.id,
                profile_id=updated.profile_id,
                canonical_key=updated.canonical_field,
                content=f"{command.question}\n{command.answer}",
                permitted_use=updated.reuse_permission,
                evidence_claim_ids=updated.evidence_claim_ids,
                provenance=updated.provenance,
            )
            if updated.approved and updated.locked
            else None
        )
        try:
            saved = self._repository.update_answer(updated, command.expected_revision, chunk)
        except ValueError as error:
            raise CandidateKnowledgeConflictError(
                "Answer changed; refresh and review the latest revision"
            ) from error
        return self._public_answer(saved)

    def list_answer_revisions(self, answer_id: str) -> list[AnswerLibraryRevision]:
        answer = self._repository.get_answer(answer_id)
        if answer is None:
            raise LookupError(f"Answer library entry {answer_id} was not found")
        return [
            AnswerLibraryRevision(
                id=revision.id,
                answer_id=revision.answer_id,
                profile_id=revision.profile_id,
                revision=revision.revision,
                question=self._cipher.decrypt_bytes(
                    revision.encrypted_question,
                    context=f"answer:{answer_id}:question",
                ).decode(),
                canonical_field=revision.canonical_field,
                answer=self._cipher.decrypt_bytes(
                    revision.encrypted_answer,
                    context=f"answer:{answer_id}:value",
                ).decode(),
                evidence_claim_ids=revision.evidence_claim_ids,
                confidence=revision.confidence,
                approved=revision.approved,
                locked=revision.locked,
                reuse_permission=revision.reuse_permission,
                provenance=revision.provenance,
                created_at=revision.created_at,
            )
            for revision in self._repository.list_answer_revisions(answer_id)
        ]

    @staticmethod
    def _normalized_question(question: str) -> str:
        return " ".join(match.group(0).casefold() for match in TOKEN_PATTERN.finditer(question))

    @staticmethod
    def _answer_validation_rules(
        command: ApplicationAnswerDraftRequest,
    ) -> dict[str, object]:
        choices = [choice.strip() for choice in command.choices]
        if any(not choice or len(choice) > 500 for choice in choices):
            raise CandidateKnowledgeError("Answer choices must contain 1 to 500 characters")
        if len({choice.casefold() for choice in choices}) != len(choices):
            raise CandidateKnowledgeError("Answer choices must be unique")
        if command.answer_kind is ApplicationAnswerKind.MULTIPLE_CHOICE and not choices:
            raise CandidateKnowledgeError("Multiple-choice answers require at least one choice")
        if command.answer_kind is not ApplicationAnswerKind.MULTIPLE_CHOICE and choices:
            raise CandidateKnowledgeError("Choices are valid only for multiple-choice answers")
        if (
            command.minimum_number is not None
            and command.maximum_number is not None
            and command.minimum_number > command.maximum_number
        ):
            raise CandidateKnowledgeError("Minimum number cannot exceed maximum number")
        if any(
            bound is not None and not math.isfinite(bound)
            for bound in (command.minimum_number, command.maximum_number)
        ):
            raise CandidateKnowledgeError("Numeric bounds must be finite")
        if command.answer_kind not in {
            ApplicationAnswerKind.NUMBER,
            ApplicationAnswerKind.SALARY,
        } and (command.minimum_number is not None or command.maximum_number is not None):
            raise CandidateKnowledgeError("Numeric bounds require a numeric or salary answer")
        try:
            earliest_date = (
                date.fromisoformat(command.earliest_date) if command.earliest_date else None
            )
            latest_date = date.fromisoformat(command.latest_date) if command.latest_date else None
        except ValueError as error:
            raise CandidateKnowledgeError("Date bounds must be valid calendar dates") from error
        if earliest_date and latest_date and earliest_date > latest_date:
            raise CandidateKnowledgeError("Earliest date cannot follow latest date")
        if command.answer_kind not in {
            ApplicationAnswerKind.DATE,
            ApplicationAnswerKind.AVAILABILITY,
        } and (command.earliest_date or command.latest_date):
            raise CandidateKnowledgeError("Date bounds require a date or availability answer")
        return {
            "choices": choices,
            "minimum_number": command.minimum_number,
            "maximum_number": command.maximum_number,
            "earliest_date": command.earliest_date,
            "latest_date": command.latest_date,
        }

    @staticmethod
    def _validate_typed_answer(
        kind: ApplicationAnswerKind, answer: str, rules: dict[str, object]
    ) -> str:
        value = answer.strip()
        if kind is ApplicationAnswerKind.EXACT and ("\n" in value or len(value) > 500):
            raise CandidateKnowledgeConflictError(
                "Exact answers must be a single value of at most 500 characters"
            )
        if kind is ApplicationAnswerKind.SHORT_TEXT and len(value) > 500:
            raise CandidateKnowledgeConflictError("Short-text answers cannot exceed 500 characters")
        if kind is ApplicationAnswerKind.YES_NO:
            normalized = value.casefold()
            if normalized not in {"yes", "no"}:
                raise CandidateKnowledgeConflictError("Yes/no answers must be Yes or No")
            return "Yes" if normalized == "yes" else "No"
        if kind in {ApplicationAnswerKind.NUMBER, ApplicationAnswerKind.SALARY}:
            try:
                numeric = float(value.replace(",", "").replace("$", ""))
            except ValueError as error:
                raise CandidateKnowledgeConflictError(
                    "Numeric answers must contain a number"
                ) from error
            if not math.isfinite(numeric):
                raise CandidateKnowledgeConflictError("Numeric answers must be finite")
            minimum = rules.get("minimum_number")
            maximum = rules.get("maximum_number")
            if isinstance(minimum, (int, float)) and numeric < minimum:
                raise CandidateKnowledgeConflictError(f"Answer must be at least {minimum:g}")
            if isinstance(maximum, (int, float)) and numeric > maximum:
                raise CandidateKnowledgeConflictError(f"Answer must be at most {maximum:g}")
            return format(numeric, ".15g")
        if kind in {ApplicationAnswerKind.DATE, ApplicationAnswerKind.AVAILABILITY}:
            try:
                parsed = date.fromisoformat(value)
            except ValueError as error:
                raise CandidateKnowledgeConflictError("Date answers must use YYYY-MM-DD") from error
            earliest = rules.get("earliest_date")
            latest = rules.get("latest_date")
            if isinstance(earliest, str) and parsed < date.fromisoformat(earliest):
                raise CandidateKnowledgeConflictError(f"Date cannot be earlier than {earliest}")
            if isinstance(latest, str) and parsed > date.fromisoformat(latest):
                raise CandidateKnowledgeConflictError(f"Date cannot be later than {latest}")
            return parsed.isoformat()
        if kind is ApplicationAnswerKind.MULTIPLE_CHOICE:
            choices = rules.get("choices", [])
            if not isinstance(choices, list) or value not in choices:
                raise CandidateKnowledgeConflictError("Answer must exactly match an allowed choice")
        return value

    def draft_application_answer(self, command: ApplicationAnswerDraftRequest) -> ApplicationAnswer:
        application = self._applications.get(command.application_id)
        if application is None:
            raise LookupError(f"Application {command.application_id} was not found")
        job = self._jobs.get(application.job_id)
        if job is None:
            raise LookupError(f"Job {application.job_id} was not found")
        self._profile(application.profile_id)
        normalized = self._normalized_question(command.question)
        validation_rules = self._answer_validation_rules(command)
        retrieved = self.retrieve(
            application.profile_id,
            RetrievalQuery(
                query=f"{command.canonical_field} {command.question}",
                permitted_use=ClaimPermittedUse(command.reuse_permission),
                limit=8,
            ),
        )
        library = next(
            (
                item
                for item in retrieved
                if item.source_type == "ANSWER" and item.canonical_key == command.canonical_field
            ),
            None,
        )
        source_type = ApplicationAnswerSource.UNANSWERED
        status = ApplicationAnswerStatus.NEEDS_REVIEW
        answer_value: str | None = None
        source_answer_id: str | None = None
        evidence_ids: list[str] = []
        confidence = 0.0
        provider_id = model_id = prompt_version = None
        limitations = ["No approved reusable answer matched the question."]
        generated_value: str | None = None
        if library is not None:
            answer_value = library.content.split("\n", 1)[-1][: command.character_limit]
            try:
                answer_value = self._validate_typed_answer(
                    command.answer_kind, answer_value, validation_rules
                )
            except CandidateKnowledgeConflictError:
                answer_value = None
                library = None
        if library is not None:
            source_type = ApplicationAnswerSource.LIBRARY_REUSE
            status = ApplicationAnswerStatus.DRAFTED
            source_answer_id = library.source_id
            evidence_ids = library.evidence_claim_ids
            confidence = library.score
            limitations = []
        elif command.allow_ai:
            if self._ai_gateway is None:
                limitations.append("AI drafting was requested but no AI Gateway is configured.")
            else:
                evidence = [item for item in retrieved if item.source_type == "CLAIM"]
                try:
                    response = self._ai_gateway.invoke(
                        AIGatewayRequest(
                            effect_key=command.effect_key,
                            task_type=AITaskType.ANSWER,
                            prompt_id="agent.answer",
                            input_data={
                                "question": command.question,
                                "canonical_field": command.canonical_field,
                                "answer_kind": command.answer_kind.value,
                                "validation_rules": validation_rules,
                                "employer": job.employer,
                                "job_title": job.title,
                                "character_limit": command.character_limit,
                                "evidence": [
                                    {
                                        "claim_id": item.source_id,
                                        "statement": item.content,
                                    }
                                    for item in evidence
                                ],
                            },
                            output_schema={
                                "type": "object",
                                "required": [
                                    "answer",
                                    "evidence_claim_ids",
                                    "needs_user",
                                ],
                                "properties": {
                                    "answer": {
                                        "type": "string",
                                        "maxLength": command.character_limit,
                                    },
                                    "evidence_claim_ids": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                    },
                                    "needs_user": {"type": "boolean"},
                                },
                                "additionalProperties": False,
                            },
                            profile_id=application.profile_id,
                            source_version=job.description_hash,
                            classification=DataClassification.EMPLOYMENT_SENSITIVE,
                            external_consent=command.external_ai_consent,
                            cache_mode="BYPASS",
                        )
                    )
                    if not isinstance(response.content, dict):
                        raise CandidateKnowledgeError("AI answer output was not an object")
                    candidate = str(response.content["answer"])
                    raw_ids = response.content["evidence_claim_ids"]
                    if not isinstance(raw_ids, list):
                        raise CandidateKnowledgeError("AI answer evidence was not a list")
                    requested_ids = [str(item) for item in raw_ids]
                    allowed_ids = {item.source_id for item in evidence}
                    if not requested_ids or not set(requested_ids) <= allowed_ids:
                        raise CandidateKnowledgeConflictError(
                            "AI answer did not cite only retrieved candidate evidence"
                        )
                    generated_value = self._validate_typed_answer(
                        command.answer_kind,
                        candidate[: command.character_limit],
                        validation_rules,
                    )
                    answer_value = generated_value
                    evidence_ids = requested_ids
                    source_type = ApplicationAnswerSource.GOVERNED_AI
                    status = ApplicationAnswerStatus.NEEDS_REVIEW
                    confidence = min(
                        (item.score for item in evidence if item.source_id in requested_ids),
                        default=0,
                    )
                    provider_id = response.provider_id
                    model_id = response.model_id
                    prompt_version = response.prompt_version
                    limitations = ["Model-generated draft requires user review."]
                    if bool(response.content["needs_user"]):
                        limitations.append("The model explicitly requested user input.")
                except (
                    AIGatewayError,
                    AIRegistryError,
                    CandidateKnowledgeError,
                ) as error:
                    limitations.append(
                        f"Governed AI drafting failed safely: {type(error).__name__}."
                    )
        now = utc_now()
        answer_id = str(uuid4())
        limit_applied = answer_value is not None and len(answer_value) >= command.character_limit
        record = ApplicationAnswerRecord(
            id=answer_id,
            application_id=application.id,
            profile_id=application.profile_id,
            job_id=application.job_id,
            revision=1,
            encrypted_question=self._cipher.encrypt_bytes(
                command.question.encode(),
                context=f"application-answer:{answer_id}:question",
            ),
            encrypted_normalized_question=self._cipher.encrypt_bytes(
                normalized.encode(),
                context=f"application-answer:{answer_id}:normalized",
            ),
            canonical_field=command.canonical_field,
            answer_kind=command.answer_kind,
            validation_rules=validation_rules,
            encrypted_value=self._cipher.encrypt_bytes(
                (answer_value or "").encode(),
                context=f"application-answer:{answer_id}:value",
            ),
            status=status,
            source_type=source_type,
            source_answer_id=source_answer_id,
            library_answer_id=None,
            evidence_claim_ids=evidence_ids,
            retrieval_results=[
                {
                    "source_type": item.source_type,
                    "source_id": item.source_id,
                    "score": item.score,
                }
                for item in retrieved
            ],
            provider_id=provider_id,
            model_id=model_id,
            prompt_version=prompt_version,
            policy_version="answer-drafting/1.0",
            confidence=confidence,
            encrypted_generated_value=(
                self._cipher.encrypt_bytes(
                    generated_value.encode(),
                    context=f"application-answer:{answer_id}:generated",
                )
                if generated_value is not None
                else None
            ),
            character_limit=command.character_limit,
            character_limit_applied=limit_applied,
            limitations=limitations,
            user_edited=False,
            reuse_permission=command.reuse_permission,
            created_at=now,
            updated_at=now,
        )
        return self._public_application_answer(self._repository.add_application_answer(record))

    def review_application_answer(
        self, answer_id: str, command: ApplicationAnswerReview
    ) -> ApplicationAnswer:
        record = self._repository.get_application_answer(answer_id)
        if record is None:
            raise LookupError(f"Application answer {answer_id} was not found")
        if command.confirmation_phrase != "SAVE REVIEWED APPLICATION ANSWER":
            raise CandidateKnowledgeError("Application answer confirmation phrase is invalid")
        if command.expected_revision != record.revision:
            raise CandidateKnowledgeConflictError(
                "Application answer changed; refresh before reviewing"
            )
        self._validate_answer_evidence(record.profile_id, command.evidence_claim_ids)
        typed_answer = self._validate_typed_answer(
            record.answer_kind, command.answer, record.validation_rules
        )
        if len(typed_answer) > record.character_limit:
            raise CandidateKnowledgeConflictError(
                f"Reviewed answer exceeds the {record.character_limit}-character limit"
            )
        original = self._cipher.decrypt_bytes(
            record.encrypted_value, context=f"application-answer:{answer_id}:value"
        ).decode()
        reviewed = record.model_copy(
            update={
                "revision": record.revision + 1,
                "encrypted_value": self._cipher.encrypt_bytes(
                    typed_answer.encode(),
                    context=f"application-answer:{answer_id}:value",
                ),
                "status": ApplicationAnswerStatus.REVIEWED,
                "source_type": ApplicationAnswerSource.USER_REVIEWED,
                "evidence_claim_ids": command.evidence_claim_ids,
                "confidence": command.confidence,
                "character_limit_applied": len(typed_answer) == record.character_limit,
                "user_edited": typed_answer != original,
                "reuse_permission": command.reuse_permission,
                "limitations": [],
                "updated_at": utc_now(),
            }
        )
        try:
            saved = self._repository.update_application_answer(reviewed, command.expected_revision)
        except ValueError as error:
            raise CandidateKnowledgeConflictError(
                "Application answer changed; refresh before reviewing"
            ) from error
        return self._public_application_answer(saved)

    def promote_application_answer(
        self, answer_id: str, command: ApplicationAnswerPromotion
    ) -> ApplicationAnswer:
        record = self._repository.get_application_answer(answer_id)
        if record is None:
            raise LookupError(f"Application answer {answer_id} was not found")
        if command.confirmation_phrase != "PROMOTE REVIEWED ANSWER":
            raise CandidateKnowledgeError("Answer promotion confirmation phrase is invalid")
        if command.expected_revision != record.revision:
            raise CandidateKnowledgeConflictError(
                "Application answer changed; refresh before promoting"
            )
        if record.status is not ApplicationAnswerStatus.REVIEWED:
            raise CandidateKnowledgeConflictError(
                "Only a reviewed application answer can be promoted"
            )
        self._validate_answer_evidence(record.profile_id, record.evidence_claim_ids)
        question, answer = self._application_answer_plaintext(record)
        library_id = str(uuid4())
        now = utc_now()
        library = AnswerLibraryRecord(
            id=library_id,
            revision=1,
            profile_id=record.profile_id,
            canonical_field=record.canonical_field,
            encrypted_question=self._cipher.encrypt_bytes(
                question.encode(), context=f"answer:{library_id}:question"
            ),
            encrypted_answer=self._cipher.encrypt_bytes(
                (answer or "").encode(), context=f"answer:{library_id}:value"
            ),
            evidence_claim_ids=record.evidence_claim_ids,
            confidence=record.confidence,
            approved=True,
            locked=True,
            reuse_permission=ClaimPermittedUse(record.reuse_permission),
            provenance={
                "source": "REVIEWED_APPLICATION_PROMOTION",
                "application_answer_id": record.id,
                "answer_kind": record.answer_kind.value,
                "validation_rules": record.validation_rules,
                "policy_version": record.policy_version,
            },
            created_at=now,
            updated_at=now,
        )
        chunk = self._chunk(
            source_type="ANSWER",
            source_id=library.id,
            profile_id=library.profile_id,
            canonical_key=library.canonical_field,
            content=f"{question}\n{answer}",
            permitted_use=library.reuse_permission,
            evidence_claim_ids=library.evidence_claim_ids,
            provenance=library.provenance,
        )
        promoted = record.model_copy(
            update={
                "revision": record.revision + 1,
                "status": ApplicationAnswerStatus.PROMOTED,
                "library_answer_id": library.id,
                "updated_at": now,
            }
        )
        try:
            saved = self._repository.promote_application_answer(
                promoted, command.expected_revision, library, chunk
            )
        except ValueError as error:
            raise CandidateKnowledgeConflictError(
                "Application answer changed; refresh before promoting"
            ) from error
        return self._public_application_answer(saved)

    def list_application_answers(self, application_id: str) -> list[ApplicationAnswer]:
        if self._applications.get(application_id) is None:
            raise LookupError(f"Application {application_id} was not found")
        return [
            self._public_application_answer(item)
            for item in self._repository.list_application_answers(application_id)
        ]

    def _application_answer_plaintext(
        self, record: ApplicationAnswerRecord
    ) -> tuple[str, str | None]:
        question = (
            self._cipher.decrypt_bytes(
                record.encrypted_question,
                context=f"application-answer:{record.id}:question",
            ).decode()
            if record.encrypted_question is not None
            else "Legacy application question requires review"
        )
        answer = self._cipher.decrypt_bytes(
            record.encrypted_value, context=f"application-answer:{record.id}:value"
        ).decode()
        return question, answer or None

    def _public_application_answer(self, record: ApplicationAnswerRecord) -> ApplicationAnswer:
        question, answer = self._application_answer_plaintext(record)
        normalized = (
            self._cipher.decrypt_bytes(
                record.encrypted_normalized_question,
                context=f"application-answer:{record.id}:normalized",
            ).decode()
            if record.encrypted_normalized_question is not None
            else self._normalized_question(question)
        )
        return ApplicationAnswer(
            id=record.id,
            application_id=record.application_id,
            profile_id=record.profile_id,
            job_id=record.job_id,
            revision=record.revision,
            question=question,
            normalized_question=normalized,
            canonical_field=record.canonical_field,
            answer_kind=record.answer_kind,
            validation_rules=record.validation_rules,
            answer=answer,
            status=record.status,
            source_type=record.source_type,
            source_answer_id=record.source_answer_id,
            library_answer_id=record.library_answer_id,
            evidence_claim_ids=record.evidence_claim_ids,
            retrieval_results=record.retrieval_results,
            provider_id=record.provider_id,
            model_id=record.model_id,
            prompt_version=record.prompt_version,
            policy_version=record.policy_version,
            confidence=record.confidence,
            character_limit=record.character_limit,
            character_limit_applied=record.character_limit_applied,
            limitations=record.limitations,
            user_edited=record.user_edited,
            reuse_permission=record.reuse_permission,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    def list_answers(self, profile_id: str) -> list[AnswerLibraryEntry]:
        self._profile(profile_id)
        return [self._public_answer(record) for record in self._repository.list_answers(profile_id)]

    def _validate_answer_evidence(self, profile_id: str, claim_ids: list[str]) -> None:
        claims = [self._repository.get_claim(claim_id) for claim_id in claim_ids]
        if any(
            claim is None
            or claim.profile_id != profile_id
            or claim.verification_status is not ClaimVerificationStatus.VERIFIED
            or not claim.locked
            for claim in claims
        ):
            raise CandidateKnowledgeConflictError(
                "Answer evidence must reference locked verified claims from this profile"
            )

    def retrieve(self, profile_id: str, command: RetrievalQuery) -> list[RetrievalResult]:
        self._profile(profile_id)
        query_hashes, query_vector = self._features(command.query)
        allowed = {
            ClaimPermittedUse.ANY,
            command.permitted_use,
        }
        if command.permitted_use is ClaimPermittedUse.ANY:
            allowed = set(ClaimPermittedUse)
        scored: list[RetrievalResult] = []
        query_set = set(query_hashes)
        for chunk in self._repository.list_chunks(profile_id):
            if chunk.permitted_use not in allowed:
                continue
            chunk_set = set(chunk.token_hashes)
            union = query_set | chunk_set
            keyword_score = len(query_set & chunk_set) / len(union) if union else 0
            vector_score = max(0.0, self._cosine(query_vector, chunk.vector))
            score = min(1.0, 0.65 * keyword_score + 0.35 * vector_score)
            if score <= 0:
                continue
            content = self._cipher.decrypt_bytes(
                chunk.encrypted_content,
                context=f"retrieval:{chunk.id}",
            ).decode()
            scored.append(
                RetrievalResult(
                    source_type=chunk.source_type,
                    source_id=chunk.source_id,
                    canonical_key=chunk.canonical_key,
                    content=content,
                    score=round(score, 6),
                    evidence_claim_ids=chunk.evidence_claim_ids,
                    provenance=chunk.provenance,
                )
            )
        return sorted(scored, key=lambda item: (-item.score, item.canonical_key))[: command.limit]

    def snapshot(self, profile_id: str) -> CandidateKnowledgeSnapshot:
        return CandidateKnowledgeSnapshot(
            profile_id=profile_id,
            documents=self.list_documents(profile_id),
            claims=self.list_claims(profile_id),
            answers=self.list_answers(profile_id),
        )

    def _profile(self, profile_id: str) -> CandidateBackup:
        profile = self._candidates.get_encrypted(profile_id)
        if profile is None:
            raise LookupError(f"Candidate profile {profile_id} was not found")
        return profile

    @staticmethod
    def _plain_tokens(value: str) -> set[str]:
        return {
            token
            for match in TOKEN_PATTERN.finditer(value)
            if (token := match.group(0).casefold()) not in TAILORING_STOP_WORDS
        }

    def _public_answer(self, record: AnswerLibraryRecord) -> AnswerLibraryEntry:
        return AnswerLibraryEntry(
            id=record.id,
            revision=record.revision,
            profile_id=record.profile_id,
            question=self._cipher.decrypt_bytes(
                record.encrypted_question, context=f"answer:{record.id}:question"
            ).decode(),
            canonical_field=record.canonical_field,
            answer=self._cipher.decrypt_bytes(
                record.encrypted_answer, context=f"answer:{record.id}:value"
            ).decode(),
            evidence_claim_ids=record.evidence_claim_ids,
            confidence=record.confidence,
            approved=record.approved,
            locked=record.locked,
            reuse_permission=record.reuse_permission,
            provenance=record.provenance,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    def _chunk(
        self,
        *,
        source_type: str,
        source_id: str,
        profile_id: str,
        canonical_key: str,
        content: str,
        permitted_use: ClaimPermittedUse,
        evidence_claim_ids: list[str],
        provenance: dict[str, object],
    ) -> RetrievalChunkRecord:
        chunk_id = f"chunk-{hashlib.sha256(f'{source_type}:{source_id}'.encode()).hexdigest()[:30]}"
        token_hashes, vector = self._features(content)
        now = utc_now()
        return RetrievalChunkRecord(
            id=chunk_id,
            profile_id=profile_id,
            source_type=source_type,
            source_id=source_id,
            canonical_key=canonical_key,
            encrypted_content=self._cipher.encrypt_bytes(
                content.encode(), context=f"retrieval:{chunk_id}"
            ),
            token_hashes=token_hashes,
            vector=vector,
            permitted_use=permitted_use,
            evidence_claim_ids=evidence_claim_ids,
            provenance={**provenance, "embedding": "keyed-hashing-v1"},
            created_at=now,
            updated_at=now,
        )

    def _features(self, text: str) -> tuple[list[str], list[float]]:
        tokens = sorted(set(TOKEN_PATTERN.findall(text.casefold())))
        hashes = [self._cipher.blind_index(token, context="retrieval-token") for token in tokens]
        vector = [0.0] * VECTOR_DIMENSIONS
        for token_hash in hashes:
            bucket = int(token_hash[:8], 16) % VECTOR_DIMENSIONS
            sign = 1.0 if int(token_hash[8:10], 16) % 2 == 0 else -1.0
            vector[bucket] += sign
        magnitude = math.sqrt(sum(value * value for value in vector))
        if magnitude:
            vector = [value / magnitude for value in vector]
        return hashes, vector

    @staticmethod
    def _cosine(left: list[float], right: list[float]) -> float:
        if len(left) != len(right):
            return 0
        return sum(a * b for a, b in zip(left, right, strict=True))
