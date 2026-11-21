"""Thin async client for Ed Discussion's (undocumented) REST API.

This module knows HTTP and Ed, and nothing about MCP. It returns Ed's JSON as
plain dicts. Trimming and formatting for the model happens in `formatting.py`.

Only GET requests exist here. The server is read-only by construction: there is
no code path that can create, edit, or delete anything on Ed.
"""

from __future__ import annotations

import logging
from typing import Any

import anyio
import httpx

from edstem_mcp.config import Settings

logger = logging.getLogger(__name__)

MAX_PAGE_SIZE = 100  # Ed silently caps `limit` at 100
LIST_FILTERS = ("unread", "unanswered", "unresolved", "starred", "watching", "mine")

_RETRY_STATUSES = {429, 502, 503, 504}
_MAX_RETRIES = 2


class EdAPIError(Exception):
    """An Ed API request failed. `str(err)` is safe to show the model."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class EdAuthError(EdAPIError):
    """401: the token is missing, wrong, or revoked."""


class EdPermissionError(EdAPIError):
    """403: the user can't see this course or thread."""


class EdNotFoundError(EdAPIError):
    """404: no such course or thread."""


class EdRateLimitError(EdAPIError):
    """429 after retries were exhausted."""


class EdClient:
    """Async client for the Ed API. Use as `async with EdClient(settings) as ed:`."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 20.0,
    ) -> None:
        self._settings = settings
        self._http = httpx.AsyncClient(
            base_url=settings.api_base_url,
            headers={
                "Authorization": f"Bearer {settings.token}",
                "Accept": "application/json",
                "User-Agent": "edstem-mcp (read-only MCP server)",
            },
            timeout=timeout,
            transport=transport,
        )

    async def __aenter__(self) -> EdClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------ core

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        params = {k: v for k, v in (params or {}).items() if v is not None}
        for attempt in range(_MAX_RETRIES + 1):
            try:
                response = await self._http.get(path, params=params)
            except httpx.TimeoutException as exc:
                raise EdAPIError(f"Ed did not respond in time ({path}).") from exc
            except httpx.HTTPError as exc:
                raise EdAPIError(f"Could not reach Ed: {exc.__class__.__name__}.") from exc

            if response.status_code in _RETRY_STATUSES and attempt < _MAX_RETRIES:
                delay = _retry_delay(response, attempt)
                logger.warning(
                    "Ed returned %s for %s; retrying in %.1fs",
                    response.status_code,
                    path,
                    delay,
                )
                await anyio.sleep(delay)
                continue
            break

        _raise_for_status(response, path)
        try:
            return response.json()
        except ValueError as exc:
            raise EdAPIError(f"Ed returned a non-JSON response for {path}.") from exc

    # ------------------------------------------------------------- endpoints

    async def get_user(self) -> dict[str, Any]:
        """Profile plus every enrolled course: GET /user."""
        return await self._get("/user")

    async def list_threads(
        self,
        course_id: int,
        *,
        limit: int = 30,
        offset: int = 0,
        sort: str = "new",
        filter: str | None = None,
        category: str | None = None,
    ) -> dict[str, Any]:
        """One page of a course's threads: GET /courses/{id}/threads.

        Ed always lists pinned threads first, then the rest in `sort` order.
        `filter` and `category` are applied server-side. Thread type is not
        (Ed ignores `type=`), so callers filter by type themselves.
        """
        return await self._get(
            f"/courses/{course_id}/threads",
            {
                "limit": min(max(limit, 1), MAX_PAGE_SIZE),
                "offset": max(offset, 0),
                "sort": sort,
                "filter": filter,
                "category": category,
            },
        )

    async def search_threads(
        self, course_id: int, query: str, *, limit: int = 20, offset: int = 0
    ) -> dict[str, Any]:
        """Full-text search: GET /courses/{id}/threads/search. Includes `total`."""
        return await self._get(
            f"/courses/{course_id}/threads/search",
            {"query": query, "limit": min(max(limit, 1), MAX_PAGE_SIZE), "offset": offset},
        )

    async def get_course_thread(self, course_id: int, number: int) -> dict[str, Any]:
        """A thread by its per-course number (the "#123" shown in the UI)."""
        return await self._get(f"/courses/{course_id}/threads/{number}")

    async def get_thread(self, thread_id: int) -> dict[str, Any]:
        """A thread by its global ID (the number in a thread's URL)."""
        return await self._get(f"/threads/{thread_id}")

    async def list_lessons(self, course_id: int) -> dict[str, Any]:
        """Lessons and modules: GET /courses/{id}/lessons."""
        return await self._get(f"/courses/{course_id}/lessons")


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    retry_after = response.headers.get("Retry-After")
    if retry_after:
        try:
            return min(float(retry_after), 10.0)
        except ValueError:
            pass
    return 1.0 * (2**attempt)


def _raise_for_status(response: httpx.Response, path: str) -> None:
    status = response.status_code
    if status < 400:
        return
    # Ed error bodies look like {"code": "bad_token", "message": "Invalid token"}.
    # A malformed or revoked token is a 400 with code "bad_token", not a 401.
    code, ed_message = _error_body(response)
    if status == 401 or code == "bad_token":
        raise EdAuthError(
            f"Ed rejected the API token ({status}: {ed_message or 'unauthorized'}). It may be "
            "wrong or revoked. Create a new one in Ed under Settings > API Tokens and update "
            "ED_API_TOKEN.",
            status,
        )
    if status == 403:
        raise EdPermissionError(f"You don't have access to this on Ed (403: {path}).", status)
    if status == 404:
        raise EdNotFoundError(f"Not found on Ed (404: {path}).", status)
    if status == 429:
        raise EdRateLimitError("Ed is rate limiting requests (429). Wait a minute and try again.", status)
    detail = f": {ed_message}" if ed_message else ""
    raise EdAPIError(f"Ed returned HTTP {status} for {path}{detail}.", status)


def _error_body(response: httpx.Response) -> tuple[str | None, str | None]:
    try:
        body = response.json()
    except ValueError:
        return None, None
    if not isinstance(body, dict):
        return None, None
    code, message = body.get("code"), body.get("message")
    return (code if isinstance(code, str) else None, message if isinstance(message, str) else None)
