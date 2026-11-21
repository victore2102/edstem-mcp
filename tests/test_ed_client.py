import httpx
import pytest
import respx
from conftest import API

from edstem_mcp import ed_client
from edstem_mcp.ed_client import (
    EdAPIError,
    EdAuthError,
    EdClient,
    EdNotFoundError,
    EdPermissionError,
    EdRateLimitError,
)

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_seconds: float) -> None:
        return None

    monkeypatch.setattr(ed_client.anyio, "sleep", instant)


@respx.mock
async def test_sends_bearer_token(settings):
    route = respx.get(f"{API}/user").mock(return_value=httpx.Response(200, json={"courses": []}))
    async with EdClient(settings) as ed:
        assert await ed.get_user() == {"courses": []}
    assert route.calls.last.request.headers["Authorization"] == "Bearer test-token"


@respx.mock
async def test_list_threads_params_and_page_cap(settings):
    route = respx.get(f"{API}/courses/5/threads").mock(return_value=httpx.Response(200, json={"threads": []}))
    async with EdClient(settings) as ed:
        await ed.list_threads(5, limit=500, offset=-3, filter="unread", category=None)
    params = dict(route.calls.last.request.url.params)
    assert params == {"limit": "100", "offset": "0", "sort": "new", "filter": "unread"}


@respx.mock
async def test_thread_endpoints(settings):
    respx.get(f"{API}/courses/5/threads/12").mock(
        return_value=httpx.Response(200, json={"thread": {"n": 12}})
    )
    respx.get(f"{API}/threads/777").mock(return_value=httpx.Response(200, json={"thread": {"id": 777}}))
    search = respx.get(f"{API}/courses/5/threads/search").mock(
        return_value=httpx.Response(200, json={"threads": [], "total": 0})
    )
    async with EdClient(settings) as ed:
        assert (await ed.get_course_thread(5, 12))["thread"] == {"n": 12}
        assert (await ed.get_thread(777))["thread"] == {"id": 777}
        await ed.search_threads(5, "exam", limit=5)
    assert search.calls.last.request.url.params["query"] == "exam"


@pytest.mark.parametrize(
    ("status", "error", "text"),
    [
        (401, EdAuthError, "API token"),
        (403, EdPermissionError, "access"),
        (404, EdNotFoundError, "Not found"),
        (500, EdAPIError, "HTTP 500"),
    ],
)
@respx.mock
async def test_error_mapping(settings, status, error, text):
    respx.get(f"{API}/user").mock(return_value=httpx.Response(status))
    async with EdClient(settings) as ed:
        with pytest.raises(error, match=text) as exc:
            await ed.get_user()
    assert exc.value.status_code == status
    assert "test-token" not in str(exc.value)


@respx.mock
async def test_retries_429_then_succeeds(settings):
    route = respx.get(f"{API}/user").mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json={"ok": 1})]
    )
    async with EdClient(settings) as ed:
        assert await ed.get_user() == {"ok": 1}
    assert route.call_count == 2


@respx.mock
async def test_gives_up_after_retries(settings):
    route = respx.get(f"{API}/user").mock(return_value=httpx.Response(429))
    async with EdClient(settings) as ed:
        with pytest.raises(EdRateLimitError):
            await ed.get_user()
    assert route.call_count == 3


@respx.mock
async def test_network_error_is_wrapped(settings):
    respx.get(f"{API}/user").mock(side_effect=httpx.ConnectError("boom"))
    async with EdClient(settings) as ed:
        with pytest.raises(EdAPIError, match="Could not reach Ed"):
            await ed.get_user()


@respx.mock
async def test_bad_token_400_is_auth_error(settings):
    respx.get(f"{API}/user").mock(
        return_value=httpx.Response(400, json={"code": "bad_token", "message": "Invalid token"})
    )
    async with EdClient(settings) as ed:
        with pytest.raises(EdAuthError, match="Invalid token"):
            await ed.get_user()


@respx.mock
async def test_other_errors_include_ed_message(settings):
    respx.get(f"{API}/user").mock(
        return_value=httpx.Response(400, json={"code": "invalid_param", "message": "bad limit"})
    )
    async with EdClient(settings) as ed:
        with pytest.raises(EdAPIError, match="HTTP 400 for /user: bad limit"):
            await ed.get_user()
