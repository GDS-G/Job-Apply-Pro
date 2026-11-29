"""Conservative real-page stage inference from observed headings and exact controls."""

import re
from collections.abc import Sequence

from job_apply_pro.domain.browser import (
    BrowserControlKind,
    BrowserObservation,
    BrowserObservedControl,
    LocatorStrategy,
)

_FORM_HEADING = re.compile(
    r"^(?:(?:job )?application(?: form)?|apply (?:for|to) .{1,180}"
    r"|(?:personal|contact|my|your) (?:information|details|application|experience)"
    r"|(?:work|employment) (?:history|experience|details)|education(?:al background)?"
    r"|(?:upload |autofill with )?(?:resume|résumé|documents)"
    r"|(?:additional|application) questions|review (?:your )?application)$",
    re.I,
)
_FIELD_LABEL = re.compile(
    r"(?:^|\b)(?:first name|last name|full name|email|e-mail|phone|telephone|resume|résumé"
    r"|cover letter|work experience|employer|education|school|address|city|postal code)(?:\b|$)",
    re.I,
)
_FORWARD_LABEL = re.compile(
    r"^(?:next|continue|review(?: application)?|save(?: and)? continue"
    r"|submit(?: application)?|send application|apply now)$",
    re.I,
)
_NATIVE = {
    BrowserControlKind.TEXT,
    BrowserControlKind.TEXT_AREA,
    BrowserControlKind.EMAIL,
    BrowserControlKind.TELEPHONE,
    BrowserControlKind.NUMBER,
    BrowserControlKind.DATE,
    BrowserControlKind.SELECT,
    BrowserControlKind.RADIO_GROUP,
    BrowserControlKind.CHECKBOX,
    BrowserControlKind.FILE_UPLOAD,
}


def is_exact_unique_control(
    control: BrowserObservedControl, controls: Sequence[BrowserObservedControl]
) -> bool:
    """Evidence of a bounded exact locator, not permission to activate the control."""
    locator = control.locator
    return bool(
        control.visible
        and not control.disabled
        and not control.read_only
        and not control.busy
        and not control.inert
        and not control.accessibility_hidden
        and not control.legal_attestation
        and control.repeat_count == 1
        and locator is not None
        and locator.exact
        and locator.strategy
        in {LocatorStrategy.LABEL, LocatorStrategy.ROLE, LocatorStrategy.TEST_ID}
        and locator.value.strip()
        and (locator.strategy is not LocatorStrategy.ROLE or (locator.name or "").strip())
        and sum(item.locator == locator for item in controls) == 1
        and sum(item.control_key == control.control_key for item in controls) == 1
    )


def has_attestation_control(observation: BrowserObservation) -> bool:
    return any(
        item.visible
        and (
            item.legal_attestation
            or item.kind
            in {
                BrowserControlKind.SIGNATURE,
                BrowserControlKind.DISCLOSURE,
            }
        )
        for item in observation.controls
    )


def infer_application_page_type(observation: BrowserObservation) -> str:
    """Infer only nonterminal stages; arbitrary body copy and confirmation text are insufficient."""
    if observation.page_type != "UNKNOWN":
        return observation.page_type
    headings = [" ".join(item.text.split()).rstrip(":") for item in observation.headings]
    if not any(_FORM_HEADING.fullmatch(value) for value in headings):
        return "UNKNOWN"
    if observation.modals or any(item.input_type == "password" for item in observation.controls):
        return "UNKNOWN"
    fields = [
        item
        for item in observation.controls
        if item.kind in _NATIVE
        and is_exact_unique_control(item, observation.controls)
        and _FIELD_LABEL.search(item.label or item.group_label or item.field_name)
    ]
    forward = [
        item
        for item in observation.controls
        if item.kind is BrowserControlKind.BUTTON
        and is_exact_unique_control(item, observation.controls)
        and _FORWARD_LABEL.fullmatch(item.label or item.text)
    ]
    if any(re.fullmatch(r"review (?:your )?application", value, re.I) for value in headings):
        final = [
            item
            for item in forward
            if re.fullmatch(r"submit application", item.label or item.text, re.I)
        ]
        # Review pages commonly contain summary text, not editable personal fields.
        # This identifies a review stage only; it never verifies or permits submission.
        return "SUBMISSION_REVIEW" if len(final) == 1 else "UNKNOWN"
    if any(
        re.fullmatch(r"(?:additional|application) questions", value, re.I) for value in headings
    ):
        questions = [
            item
            for item in observation.controls
            if item.kind in _NATIVE
            and item.kind is not BrowserControlKind.FILE_UPLOAD
            and (item.label or item.group_label).strip()
            and is_exact_unique_control(item, observation.controls)
        ]
        next_controls = [
            item
            for item in forward
            if re.fullmatch(r"next|continue|save(?: and)? continue", item.label or item.text, re.I)
        ]
        return "QUESTIONNAIRE" if questions and len(next_controls) == 1 else "UNKNOWN"
    # A bare title or newsletter field cannot establish an application form.
    if not fields or not forward:
        return "UNKNOWN"
    if any(item.kind is BrowserControlKind.FILE_UPLOAD for item in fields) and any(
        re.search(r"resume|résumé|documents", value, re.I) for value in headings
    ):
        return "DOCUMENT_UPLOAD"
    return "APPLICATION_FORM"
