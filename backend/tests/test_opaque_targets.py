from typing import Any

import pytest

from job_apply_pro.browser.opaque_targets import (
    OpaqueTargetError,
    OpaqueTargetStore,
    safe_target_url,
)
from test_application_routing import link, observation

URL = "https://careers.example.com/apply?job=42&private=do-not-persist#step"


def captured(store: OpaqueTargetStore) -> Any:
    raw = link(URL, resolvedHref=URL)
    return store.capture("session", observation(controls=[raw]), [raw])


def test_exact_query_is_private_and_reference_is_one_use() -> None:
    store = OpaqueTargetStore()
    seen = captured(store)
    target = seen.controls[0].observed_target
    assert target is not None
    assert "do-not-persist" not in seen.model_dump_json()
    assert "do-not-persist" not in repr(store._targets)
    assert target.display_url == "https://careers.example.com/apply"
    args = dict(
        reference=target.reference,
        session_id="session",
        source_sequence=1,
        source_page_fingerprint=seen.page_fingerprint,
        approved_origin=target.origin,
        live_observation=seen,
        live_href=URL,
    )
    assert store.consume(**args) == URL
    with pytest.raises(OpaqueTargetError, match="EXPIRED_OR_CONSUMED"):
        store.consume(**args)


@pytest.mark.parametrize(
    "change", ["href", "session", "sequence", "origin", "page", "locator", "content", "account"]
)
def test_changed_evidence_consumes_and_rejects(change: str) -> None:
    store = OpaqueTargetStore()
    seen = captured(store)
    target = seen.controls[0].observed_target
    assert target is not None
    args: dict[str, Any] = dict(
        reference=target.reference,
        session_id="session",
        source_sequence=1,
        source_page_fingerprint=seen.page_fingerprint,
        approved_origin=target.origin,
        live_observation=seen,
        live_href=URL,
    )
    if change == "content":
        args["live_observation"] = seen.model_copy(
            update={"visible_text": "Changed job requirements"}
        )
    elif change == "account":
        from job_apply_pro.domain.browser import BrowserAuthorityContext

        args["live_observation"] = seen.model_copy(
            update={
                "authority_context": BrowserAuthorityContext(
                    browser_context_id="c" * 43, account_context_fingerprint="a" * 64
                )
            }
        )
    elif change == "href":
        args["live_href"] = URL.replace("42", "43")
    elif change == "page":
        args["live_observation"] = seen.model_copy(update={"page_fingerprint": "changed"})
    elif change == "locator":
        args["live_observation"] = observation(controls=[link(URL, label="Different")])
    else:
        key = {"session": "session_id", "sequence": "source_sequence", "origin": "approved_origin"}[
            change
        ]
        args[key] = 2 if change == "sequence" else "different"
    with pytest.raises(OpaqueTargetError, match="NO_LONGER_MATCHES"):
        store.consume(**args)
    assert target.reference not in store._targets


def test_recapture_and_expiration_invalidate_old_references() -> None:
    now = [1.0]
    store = OpaqueTargetStore(clock=lambda: now[0])
    before = captured(store).controls[0].observed_target
    assert before is not None
    seen = captured(store)
    assert before.reference not in store._targets
    now[0] = 302
    store.discard_session("unrelated")
    assert not store._targets
    assert seen.controls[0].observed_target is not None


@pytest.mark.parametrize(
    "updates",
    [
        dict(href_download=True),
        dict(disabled=True),
        dict(busy=True),
        dict(visible=False),
        dict(inert=True),
        dict(href_has_credentials=True),
    ],
)
def test_unsafe_link_never_issues_reference(updates: dict[str, Any]) -> None:
    raw = link(URL, resolvedHref=URL, **updates)
    seen = OpaqueTargetStore().capture("session", observation(controls=[raw]), [raw])
    assert seen.controls[0].observed_target is None


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "file:///tmp/a",
        "https://u:p@example.com/a",
        "http://example.com/a",
        "https://127.0.0.1/a",
        "https://10.0.0.1/a",
        "https://localhost/a",
        "https://host.local/a",
        "https://example.com\\@evil.com/a",
    ],
)
def test_url_boundaries(url: str) -> None:
    with pytest.raises(OpaqueTargetError, match="TARGET_URL_NOT_ADMISSIBLE"):
        safe_target_url(url, "https://www.linkedin.com/jobs/view/123")


def test_explicit_loopback_fixture_and_duplicate_link_boundaries() -> None:
    assert (
        safe_target_url("http://127.0.0.1:2/a?q=x", "http://127.0.0.1:1/")[0]
        == "http://127.0.0.1:2"
    )
    raw = [link(URL, resolvedHref=URL), link(URL, resolvedHref=URL, index=1, control_key="other")]
    seen = OpaqueTargetStore().capture("session", observation(controls=raw), raw)
    assert all(c.observed_target is None for c in seen.controls)


def test_public_roundtrip_keeps_opaque_metadata_without_private_url() -> None:
    store = OpaqueTargetStore()
    seen = captured(store)
    restored = type(seen).model_validate_json(seen.model_dump_json())
    assert restored.controls[0].observed_target == seen.controls[0].observed_target


@pytest.mark.parametrize("error_type", [RuntimeError, ValueError, PermissionError, LookupError])
def test_worker_boundary_never_serializes_arbitrary_exception_text(
    error_type: type[Exception],
) -> None:
    import json

    from job_apply_pro.browser.worker_process import _response

    response = _response("fixture", error=error_type("https://example.com/apply?secret=do-not-log"))
    assert "do-not-log" not in response
    assert json.loads(response)["error"]["message"] == "BROWSER_WORKER_OPERATION_FAILED"
