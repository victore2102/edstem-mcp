"""Shared test helpers.

All fixtures are synthetic. They copy the *shape* of real Ed responses
but contain no real names, emails, or posts.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError

from edstem_mcp.config import Settings

API = "https://ed.test/api"
CHICAGO = ZoneInfo("America/Chicago")
# Fri Nov 20 2026, noon in Chicago
NOW = datetime(2026, 11, 20, 18, 0, tzinfo=UTC)

STAFF_ID = 1
STUDENT_ID = 2


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class MemoryKeyring(KeyringBackend):
    """In-memory credential store, so tests never touch the real Keychain/Credential Manager."""

    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.store.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.store[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if self.store.pop((service, username), None) is None:
            raise PasswordDeleteError("not found")


@pytest.fixture(autouse=True)
def memory_keyring() -> Any:
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture
def settings() -> Settings:
    return Settings(token="test-token", api_base_url=API, timezone=CHICAGO)


def enrollment(
    course_id: int,
    code: str,
    *,
    name: str = "",
    year: str = "2026",
    session: str = "Fall",
    status: str = "active",
    discussion: bool | None = True,
    lessons: bool = False,
    categories: tuple[str, ...] = ("General", "Assignments", "Announcements"),
) -> dict[str, Any]:
    features: dict[str, Any] = {"analytics": True, "lessons": lessons}
    if discussion is not None:  # real Ed omits the key for forum-less courses
        features["discussion"] = discussion
    return {
        "course": {
            "id": course_id,
            "code": code,
            "name": name,
            "year": year,
            "session": session,
            "status": status,
            "features": features,
            "settings": {
                "discussion": {"categories": [{"name": c, "subcategories": []} for c in categories]}
            },
        },
        "role": {"role": "student", "course_id": course_id},
        "lab": None,
        "last_active": "2026-11-19T10:00:00.000000+11:00",
    }


def user_payload() -> dict[str, Any]:
    return {
        "user": {
            "id": 99,
            "name": "Test User",
            "email": "test@example.com",
            "settings": {"tz": "America/Chicago"},
        },
        "courses": [
            enrollment(101, "CS 1000 O01", name="Intro Testing (Fall 2026)"),
            enrollment(102, "CS 2000 O01 - Fall 2026", name="Advanced Mocking", lessons=True),
            enrollment(201, "CS 1000 O01", name="Intro Testing", year="2026", session="Spring"),
            enrollment(301, "CS 1000 (Public Access)", year="2025", session="Year-Round", discussion=None),
            enrollment(401, "CS 3000", year="2025", session="Fall", status="archived"),
        ],
        "realms": [{"id": 1, "name": "Test U"}],
        "time": "2026-11-21T05:00:00.123456789+11:00",
    }


def users() -> list[dict[str, Any]]:
    return [
        {"id": STAFF_ID, "name": "Prof Staff", "role": "user", "course_role": "admin", "avatar": None},
        {"id": STUDENT_ID, "name": "Sam Student", "role": "user", "course_role": "student", "avatar": None},
    ]


def thread(
    number: int,
    *,
    thread_id: int | None = None,
    course_id: int = 101,
    title: str = "A thread",
    type: str = "post",
    category: str = "General",
    user_id: int = STUDENT_ID,
    created_at: str = "2026-11-18T10:00:00.000000+11:00",
    updated_at: str | None = None,
    pinned: bool = False,
    seen: bool = True,
    content: str | None = None,
    answers: list[dict[str, Any]] | None = None,
    comments: list[dict[str, Any]] | None = None,
    reply_count: int = 0,
) -> dict[str, Any]:
    body = content or f'<document version="2.0"><paragraph>Body of {title}</paragraph></document>'
    return {
        "id": thread_id or 9000 + number,
        "user_id": user_id,
        "course_id": course_id,
        "number": number,
        "type": type,
        "title": title,
        "content": body,
        "document": f"Body of {title}",
        "category": category,
        "subcategory": "",
        "is_pinned": pinned,
        "is_seen": seen,
        "is_anonymous": False,
        "is_locked": False,
        "is_answered": False,
        "is_staff_answered": False,
        "is_student_answered": False,
        "accepted_id": None,
        "reply_count": reply_count,
        "created_at": created_at,
        "updated_at": updated_at or created_at,
        "answers": answers or [],
        "comments": comments or [],
    }


def reply(
    reply_id: int,
    *,
    type: str = "comment",
    user_id: int = STUDENT_ID,
    text: str = "a reply",
    endorsed: bool = False,
    created_at: str = "2026-11-18T12:00:00.000000+11:00",
    children: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "id": reply_id,
        "user_id": user_id,
        "type": type,
        "kind": "normal",
        "content": f'<document version="2.0"><paragraph>{text}</paragraph></document>',
        "document": text,
        "is_endorsed": endorsed,
        "is_anonymous": False,
        "created_by_bot_id": None,
        "created_at": created_at,
        "comments": children or [],
    }
