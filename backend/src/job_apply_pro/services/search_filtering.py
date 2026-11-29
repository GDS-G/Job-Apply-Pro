"""Pure filtering of observed evidence. Unknown strict requirements never match."""

from job_apply_pro.domain.search_policy import (
    FilterOutcome as O,
)
from job_apply_pro.domain.search_policy import (
    SearchFilterAssessment,
    SearchFilters,
    SearchListingEvidence,
)


def assess_filters(
    filters: SearchFilters, evidence: SearchListingEvidence
) -> SearchFilterAssessment:
    fields: dict[str, O] = {}
    for rule, field in (("titles", "title"), ("employers", "employer"), ("locations", "location")):
        terms = getattr(filters, rule)
        if terms:
            value = getattr(evidence, field)
            fields[rule] = (
                O.UNKNOWN
                if not value
                else (
                    O.MATCH if any(t.casefold() in value.casefold() for t in terms) else O.NO_MATCH
                )
            )
    if filters.remote is not None:
        fields["remote"] = (
            O.UNKNOWN
            if evidence.remote is None
            else (O.MATCH if filters.remote == evidence.remote else O.NO_MATCH)
        )
    for rule in ("required_keywords", "excluded_keywords"):
        terms = getattr(filters, rule)
        if terms:
            if not evidence.description:
                fields[rule] = O.UNKNOWN
            else:
                text = evidence.description.casefold()
                matches = [term.casefold() in text for term in terms]
                passes = all(matches) if rule == "required_keywords" else not any(matches)
                fields[rule] = O.MATCH if passes else O.NO_MATCH
    for rule in (
        "minimum_compensation",
        "maximum_posting_age_days",
        "maximum_travel_percent",
        "clearance",
        "sponsorship",
        "industry",
        "seniority",
    ):
        if getattr(filters, rule) is not None:
            fields[rule] = O.UNKNOWN
    outcome = (
        O.NO_MATCH
        if O.NO_MATCH in fields.values()
        else (O.UNKNOWN if O.UNKNOWN in fields.values() else O.MATCH)
    )
    return SearchFilterAssessment(outcome=outcome, fields=fields, eligible=outcome == O.MATCH)
