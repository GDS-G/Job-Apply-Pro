import pytest

from job_apply_pro.domain.browser import BrowserControlKind
from job_apply_pro.domain.portals import PortalKind
from job_apply_pro.portals.board_adapters import BoardAdapterError
from job_apply_pro.services.search_observation import observe_search_page
from test_board_adapters import control, observation
from test_search_policy import ORIGIN, binding


@pytest.mark.parametrize("query", [True, False])
def test_redacted_pagination_query_is_never_followed(query: bool) -> None:
    captured = observation(
        PortalKind.LINKEDIN,
        url=ORIGIN + "/jobs/search/",
        structured_job_postings_complete=True,
        controls=[
            control(
                "next",
                "Next",
                tag="a",
                kind=BrowserControlKind.LINK,
                resolved_href=ORIGIN + "/jobs/search/page2",
                href_has_query=query,
            )
        ],
    )
    if query:
        with pytest.raises(BoardAdapterError, match="safe observed"):
            observe_search_page(captured, binding(), now=captured.observed_at)
    else:
        assert (
            observe_search_page(captured, binding(), now=captured.observed_at).next_url
            == ORIGIN + "/jobs/search/page2"
        )
