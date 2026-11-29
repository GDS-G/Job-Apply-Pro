import json

import pytest

from job_apply_pro.browser.structured_jobs import parse_structured_job_postings


def _posting() -> dict[str, object]:
    return {
        "@type": "JobPosting",
        "title": "Fixture Engineer",
        "hiringOrganization": {"name": "Example Systems"},
        "description": "<p>Requirements</p><ul><li>Python</li><li>AWS</li></ul>",
        "identifier": {"value": "456"},
    }


def test_structured_job_posting_decodes_text_without_browser_html() -> None:
    source = _posting()
    source["description"] = (
        "<p>Build <strong>reliable</strong> systems.</p>"
        '<img src="http://127.0.0.1:1/do-not-fetch">'
        "<script>secret()</script><style>hidden</style><p>Python<br>AWS &amp; SQL</p>"
    )

    postings, complete = parse_structured_job_postings(
        [json.dumps({"@graph": [source]})], complete=True
    )

    assert complete
    assert len(postings) == 1
    assert postings[0].description == "Build reliable systems.\nPython\nAWS & SQL"
    assert postings[0].identifier == "456"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", {"toString": None}),
        ("title", "x" * 201),
        ("hiringOrganization", {"name": ["Example"]}),
        ("description", {"html": "Not text"}),
        ("description", "x" * 50_001),
        ("identifier", 456),
        ("url", ["https://www.linkedin.com/jobs/view/456"]),
        ("jobLocation", [{"address": "First"}, {"address": "Second"}]),
        ("description", "\ud800"),
        ("title", "Title\u0000"),
        ("url", "https://user:fixture-secret@www.linkedin.com/jobs/view/456"),
        ("url", "https://www.linkedin.com/jobs/view/456?token=fixture-secret"),
        ("url", "https://www.linkedin.com/jobs/view/456#fixture-secret"),
    ],
    ids=[
        "object-title",
        "oversized-title",
        "array-employer",
        "object-description",
        "oversized-description",
        "numeric-identifier",
        "array-url",
        "multiple-locations",
        "unpaired-surrogate",
        "control-character",
        "credential-url",
        "query-url",
        "fragment-url",
    ],
)
def test_structured_job_posting_rejects_wrong_types_and_truncation(
    field: str, value: object
) -> None:
    source = _posting()
    source[field] = value

    assert parse_structured_job_postings([json.dumps(source)], complete=True) == (
        [],
        False,
    )


@pytest.mark.parametrize(
    "scripts",
    [
        ["not-json"],
        ['{"@type":"JobPosting","@type":"Thing"}'],
        ["[1]"],
        [None],
        ["x" * 250_001],
        [" " * 250_000] * 3,
        [""] * 21,
        [json.dumps([_posting()] * 6)],
        [json.dumps({"@graph": [_posting()] * 21})],
        [json.dumps(_posting()), "not-json"],
    ],
)
def test_structured_job_posting_incomplete_evidence_is_unavailable(
    scripts: list[str | None],
) -> None:
    assert parse_structured_job_postings(scripts, complete=True) == ([], False)


def test_structured_job_posting_preserves_multiple_records_for_review_refusal() -> None:
    postings, complete = parse_structured_job_postings(
        [json.dumps([_posting(), _posting()])], complete=True
    )
    assert complete
    assert len(postings) == 2


def test_structured_job_posting_refuses_capture_overflow() -> None:
    assert parse_structured_job_postings([json.dumps(_posting())], complete=False) == (
        [],
        False,
    )


def test_structured_job_posting_remote_requires_exact_type() -> None:
    source = _posting()
    source["jobLocationType"] = "NOT_TELECOMMUTE"
    postings, complete = parse_structured_job_postings([json.dumps(source)], complete=True)
    assert complete
    assert postings[0].location is None
    source["jobLocationType"] = "TELECOMMUTE"
    postings, complete = parse_structured_job_postings([json.dumps(source)], complete=True)
    assert complete
    assert postings[0].location == "Remote"


@pytest.mark.parametrize("host", ["indeed.com", "www.indeed.com"])
def test_structured_job_posting_preserves_public_indeed_identity(host: str) -> None:
    source = _posting()
    source["url"] = f"https://{host}/viewjob?jk=0123456789abcdef"
    postings, complete = parse_structured_job_postings([json.dumps(source)], complete=True)
    assert complete
    assert postings[0].source_url == source["url"]


@pytest.mark.parametrize(
    "url",
    [
        "https://www.indeed.com/viewjob?jk=0123456789abcdef&token=secret",
        "https://www.indeed.com/viewjob?jk=0123456789abcdef&jk=0123456789abcdef",
        "https://www.indeed.com/viewjob?jk=0123456789abcdef&",
        "https://www.indeed.com/viewjob?%6ak=0123456789abcdef",
        "https://www.indeed.com/viewjob?jk=%300123456789abcdef",
        "https://www.indeed.com/viewjob?jk=0123456789abcdef#secret",
        "https://www.indeed.com/viewjob?jk=not-a-public-job-id",
        "https://www.indeed.com/account?jk=0123456789abcdef",
        "https://www.indeed.com.attacker.example/viewjob?jk=0123456789abcdef",
        "https://attacker.example/viewjob?jk=0123456789abcdef",
        "http://www.indeed.com/viewjob?jk=0123456789abcdef",
        "https://user:secret@www.indeed.com/viewjob?jk=0123456789abcdef",
        "https://www.indeed.com:8443/viewjob?jk=0123456789abcdef",
    ],
)
def test_structured_job_posting_rejects_noncanonical_job_queries(url: str) -> None:
    source = _posting()
    source["url"] = url
    assert parse_structured_job_postings([json.dumps(source)], complete=True) == ([], False)


@pytest.mark.parametrize(
    "url",
    [
        "https://www.glassdoor.com/job-listing/software-engineer-example.htm?jl=1234567890",
        "https://glassdoor.com/job-listing/software-engineer-example.htm?jl=1234567890",
        "https://www.ziprecruiter.com/jobs/example/software-engineer?jid=0123456789abcdef",
        "https://ziprecruiter.com/jobs/example/software-engineer?jid=0123456789abcdef",
    ],
)
def test_structured_job_posting_preserves_public_board_identity(url: str) -> None:
    source = _posting()
    source["url"] = url
    postings, complete = parse_structured_job_postings([json.dumps(source)], complete=True)
    assert complete
    assert postings[0].source_url == url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.glassdoor.com/job-listing/job.htm?jl=123456&token=secret",
        "https://www.glassdoor.com/job-listing/job.htm?jl=123456&jl=123456",
        "https://www.glassdoor.com/job-listing/job.htm?jl=12345",
        "https://www.glassdoor.com/job-listing/job.htm?jl=123456#secret",
        "https://www.glassdoor.com/account?jl=123456",
        "https://glassdoor.com.attacker.example/job-listing/job.htm?jl=123456",
        "https://www.ziprecruiter.com/jobs/example/job?jid=0123456789abcdef&token=secret",
        "https://www.ziprecruiter.com/jobs/example/job?jid=0123456789abcdef&jid=0123456789abcdef",
        "https://www.ziprecruiter.com/jobs/example/job?jid=not-a-public-id",
        "https://www.ziprecruiter.com/jobs/example/job?jid=0123456789abcdef#secret",
        "https://www.ziprecruiter.com/account?jid=0123456789abcdef",
        "https://ziprecruiter.com.attacker.example/jobs/example/job?jid=0123456789abcdef",
    ],
)
def test_structured_job_posting_rejects_unsafe_board_queries(url: str) -> None:
    source = _posting()
    source["url"] = url
    assert parse_structured_job_postings([json.dumps(source)], complete=True) == ([], False)
