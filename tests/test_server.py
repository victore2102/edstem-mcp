"""End-to-end tests through a real MCP client connected in-process.

These exercise the full MCP path: tool discovery, JSON-schema argument
validation, our tool code, formatting, and the Ed client (with Ed itself
mocked by respx).
"""

import dataclasses

import httpx
import pytest
import respx
from conftest import API, NOW, STAFF_ID, reply, thread, user_payload, users
from mcp import Client
from mcp.types import TextContent, TextResourceContents

from edstem_mcp.config import ConfigError
from edstem_mcp.server import EdState, build_server

pytestmark = pytest.mark.anyio


def make_server(settings):
    return build_server(EdState(settings_loader=lambda: settings, clock=lambda: NOW))


def mock_user():
    return respx.get(f"{API}/user").mock(return_value=httpx.Response(200, json=user_payload()))


def threads_page(*threads):
    return httpx.Response(200, json={"sort_key": "", "threads": list(threads), "users": users()})


def text_of(content):
    assert isinstance(content, TextContent | TextResourceContents)
    return content.text


async def call(server, name, args=None):
    async with Client(server) as client:
        result = await client.call_tool(name, args or {})
    return result.is_error, text_of(result.content[0])


async def test_tools_are_listed_and_read_only(settings):
    async with Client(make_server(settings)) as client:
        tools = (await client.list_tools()).tools
        prompts = (await client.list_prompts()).prompts
        templates = (await client.list_resource_templates()).resource_templates
    names = {t.name for t in tools}
    assert names == {
        "list_courses",
        "list_threads",
        "get_thread",
        "search_threads",
        "get_announcements",
        "get_recent_activity",
        "list_lessons",
    }
    for t in tools:
        assert t.annotations is not None
        assert t.annotations.read_only_hint is True
        assert t.annotations.destructive_hint is False
        assert t.description
    assert [p.name for p in prompts] == ["weekly_ed_digest"]
    assert templates[0].uri_template == "ed://courses/{course_id}/threads/{number}"


@respx.mock
async def test_list_courses_current(settings):
    mock_user()
    is_error, text = await call(make_server(settings), "list_courses")
    assert not is_error
    assert "2 of 5 courses match scope='current'" in text
    assert "course_id 101" in text and "course_id 102" in text
    assert "course_id 201" not in text
    assert "test@example.com" not in text  # never leak profile fields


async def test_missing_token_is_a_readable_tool_error():
    def no_token():
        raise ConfigError("ED_API_TOKEN is not set.")

    server = build_server(EdState(settings_loader=no_token, clock=lambda: NOW))
    is_error, text = await call(server, "list_courses")
    assert is_error and "ED_API_TOKEN is not set" in text


@respx.mock
async def test_list_threads_passthrough_pagination(settings):
    mock_user()
    route = respx.get(f"{API}/courses/101/threads").mock(
        return_value=threads_page(thread(3, title="Three"), thread(2, title="Two"), thread(1, title="One"))
    )
    is_error, text = await call(make_server(settings), "list_threads", {"course": "CS1000", "limit": 2})
    assert not is_error
    assert "#3 **Three**" in text and "#2 **Two**" in text and "#1 **One**" not in text
    assert "offset=2" in text
    assert route.calls.last.request.url.params["limit"] == "3"  # asks for one extra to detect "more"


@respx.mock
async def test_list_threads_since_and_type_filter_locally(settings):
    mock_user()
    respx.get(f"{API}/courses/101/threads").mock(
        return_value=threads_page(
            thread(
                50,
                title="Old pinned",
                type="announcement",
                pinned=True,
                created_at="2026-09-01T10:00:00+10:00",
            ),
            thread(49, title="New ann", type="announcement", created_at="2026-11-19T10:00:00+11:00"),
            thread(48, title="New post", type="post", created_at="2026-11-18T10:00:00+11:00"),
            thread(47, title="Old ann", type="announcement", created_at="2026-10-01T10:00:00+10:00"),
        )
    )
    is_error, text = await call(
        make_server(settings),
        "list_threads",
        {"course": "101", "thread_type": "announcement", "since": "7d"},
    )
    assert not is_error, text
    assert "New ann" in text
    assert "Old pinned" not in text and "New post" not in text and "Old ann" not in text


@respx.mock
async def test_list_threads_validates_category(settings):
    mock_user()
    is_error, text = await call(make_server(settings), "list_threads", {"course": "101", "category": "Nope"})
    assert is_error and "Valid categories: General, Assignments, Announcements" in text


@respx.mock
async def test_list_threads_rejects_forumless_course(settings):
    mock_user()
    is_error, text = await call(make_server(settings), "list_threads", {"course": "301"})
    assert is_error and "no discussion forum" in text


@respx.mock
async def test_announcements_for_forumless_course_is_an_error(settings):
    mock_user()
    is_error, text = await call(make_server(settings), "get_announcements", {"course": "301"})
    assert is_error and "no discussion forum" in text


async def test_schema_validation_rejects_bad_args(settings):
    is_error, text = await call(make_server(settings), "list_threads", {"course": "101", "limit": 999})
    assert is_error


@respx.mock
async def test_get_thread_by_number(settings):
    mock_user()
    t = thread(7, title="Question", type="question", answers=[reply(1, type="answer", user_id=STAFF_ID)])
    respx.get(f"{API}/courses/101/threads/7").mock(
        return_value=httpx.Response(200, json={"thread": t, "users": users()})
    )
    is_error, text = await call(make_server(settings), "get_thread", {"course": "CS 1000", "thread": "#7"})
    assert not is_error
    assert "## #7: Question" in text and "STAFF" in text


@respx.mock
async def test_get_thread_by_url_needs_no_course(settings):
    route = respx.get(f"{API}/threads/5550001").mock(
        return_value=httpx.Response(200, json={"thread": thread(42, thread_id=5550001), "users": users()})
    )
    respx.get(f"{API}/user").mock(return_value=httpx.Response(200, json=user_payload()))
    is_error, text = await call(
        make_server(settings),
        "get_thread",
        {"thread": "https://edstem.org/us/courses/101/discussion/5550001"},
    )
    assert not is_error and route.called
    assert "## #42" in text


@respx.mock
async def test_search(settings):
    mock_user()
    respx.get(f"{API}/courses/101/threads/search").mock(
        return_value=httpx.Response(
            200, json={"threads": [thread(5, title="Midterm info")], "total": 12, "users": users()}
        )
    )
    is_error, text = await call(
        make_server(settings), "search_threads", {"course": "101", "query": "midterm", "limit": 1}
    )
    assert not is_error
    assert "12 total matches" in text and "offset=1" in text


@respx.mock
async def test_announcements_across_current_courses(settings):
    mock_user()
    respx.get(f"{API}/courses/101/threads").mock(
        return_value=threads_page(
            thread(
                10,
                title="Exam moved",
                type="announcement",
                user_id=STAFF_ID,
                created_at="2026-11-19T10:00:00+11:00",
            ),
            thread(
                9, title="Staff tip", type="post", user_id=STAFF_ID, created_at="2026-11-18T10:00:00+11:00"
            ),
            thread(8, title="Student post", type="post", created_at="2026-11-18T09:00:00+11:00"),
            thread(1, title="Ancient", type="announcement", created_at="2026-08-01T10:00:00+10:00"),
        )
    )
    other = respx.get(f"{API}/courses/102/threads").mock(return_value=threads_page())
    is_error, text = await call(make_server(settings), "get_announcements", {"since": "7d"})
    assert not is_error, text
    assert "Exam moved" in text and "Staff tip" in text
    assert "Student post" not in text and "Ancient" not in text
    assert "<ed-content" in text
    assert other.called  # both current courses were checked
    _, no_staff = await call(
        make_server(settings), "get_announcements", {"since": "7d", "include_staff_posts": False}
    )
    assert "Staff tip" not in no_staff


OLD = "2026-10-01T10:00:00+10:00"
NEW = "2026-11-19T10:00:00+11:00"


def thread_detail(t):
    return httpx.Response(200, json={"thread": t, "users": users()})


@respx.mock
async def test_recent_activity_finds_new_replies_on_old_threads(settings):
    mock_user()
    old_with_staff = thread(
        20,
        title="Old thread, new staff reply",
        created_at=OLD,
        updated_at=NEW,
        reply_count=3,
        answers=[reply(1, type="answer", text="old answer text", created_at=OLD)],
        comments=[
            reply(
                2,
                user_id=STAFF_ID,
                text="staff correction",
                created_at=NEW,
                children=[reply(3, text="student follow-up", created_at=NEW)],
            )
        ],
    )
    viewed_only = thread(
        21, title="Bumped by views", created_at=OLD, updated_at=NEW, reply_count=1,
        comments=[reply(4, text="stale", created_at=OLD)],
    )  # fmt: skip
    stale = thread(22, title="Stale thread", created_at=OLD, reply_count=2)
    no_replies = thread(23, title="No replies", created_at=OLD, updated_at=NEW)
    student_only = thread(
        24, title="Student chat", created_at=NEW, reply_count=1,
        comments=[reply(5, text="student reply", created_at="2026-11-20T09:00:00+11:00")],
    )  # fmt: skip
    respx.get(f"{API}/courses/101/threads").mock(
        return_value=threads_page(student_only, viewed_only, old_with_staff, stale, no_replies)
    )
    respx.get(f"{API}/courses/102/threads").mock(return_value=threads_page())
    fetched = {t["id"]: respx.get(f"{API}/threads/{t['id']}").mock(return_value=thread_detail(t))
               for t in (old_with_staff, viewed_only, stale, no_replies, student_only)}  # fmt: skip

    is_error, text = await call(make_server(settings), "get_recent_activity", {"since": "7d"})
    assert not is_error, text
    assert "staff correction" in text and "student follow-up" in text and "student reply" in text
    assert "old answer text" not in text and "Bumped by views" not in text
    assert text.index("Old thread, new staff reply") < text.index("Student chat")  # staff first
    assert "STAFF" in text and "<ed-content" in text
    assert not fetched[stale["id"]].called and not fetched[no_replies["id"]].called

    _, staff = await call(make_server(settings), "get_recent_activity", {"since": "7d", "replies": "staff"})
    assert "staff correction" in staff and "Student chat" not in staff and "student follow-up" not in staff

    _, notable = await call(
        make_server(settings), "get_recent_activity", {"since": "7d", "replies": "notable"}
    )
    assert "staff correction" in notable and "Student chat" not in notable

    _, capped = await call(make_server(settings), "get_recent_activity", {"since": "7d", "max_threads": 1})
    assert "Checked the 1 most recently active of 3" in capped


@respx.mock
@pytest.mark.parametrize(
    ("source", "fix"), [("credential store", "token set"), ("env", "restart your AI client")]
)
async def test_auth_failure_resets_so_a_new_token_is_used(settings, source, fix):
    loads = []

    def loader():
        loads.append(1)
        return dataclasses.replace(settings, token_source=source)

    respx.get(f"{API}/user").mock(
        side_effect=[
            httpx.Response(400, json={"code": "bad_token", "message": "Invalid token"}),
            httpx.Response(200, json=user_payload()),
        ]
    )
    server = build_server(EdState(settings_loader=loader, clock=lambda: NOW))
    async with Client(server) as client:
        first = await client.call_tool("list_courses", {})
        second = await client.call_tool("list_courses", {})
    assert first.is_error and fix in text_of(first.content[0])
    assert not second.is_error
    assert len(loads) == 2  # settings (and so the token) were loaded again


@respx.mock
async def test_lessons(settings):
    mock_user()
    respx.get(f"{API}/courses/102/lessons").mock(
        return_value=httpx.Response(
            200,
            json={
                "lessons": [
                    {
                        "id": 5,
                        "course_id": 102,
                        "module_id": 1,
                        "index": 0,
                        "title": "Week 1",
                        "status": "attempted",
                        "is_hidden": False,
                        "effective_due_at": "2026-11-23T23:59:00+11:00",
                    },
                    {
                        "id": 6,
                        "course_id": 102,
                        "module_id": 1,
                        "index": 1,
                        "title": "Hidden",
                        "is_hidden": True,
                    },
                ],
                "modules": [{"id": 1, "name": "Module A"}],
            },
        )
    )
    is_error, text = await call(make_server(settings), "list_lessons", {"course": "CS2000"})
    assert not is_error
    assert "**Week 1** [Module A]" in text and "due Mon Nov 23 2026" in text and "Hidden" not in text


@respx.mock
async def test_thread_resource(settings):
    respx.get(f"{API}/user").mock(return_value=httpx.Response(200, json=user_payload()))
    respx.get(f"{API}/courses/101/threads/4").mock(
        return_value=httpx.Response(200, json={"thread": thread(4, title="Res"), "users": users()})
    )
    async with Client(make_server(settings)) as client:
        result = await client.read_resource("ed://courses/101/threads/4")
    assert "## #4: Res" in text_of(result.contents[0])


async def test_prompt(settings):
    async with Client(make_server(settings)) as client:
        result = await client.get_prompt("weekly_ed_digest", {"since": "2026-11-13"})
    text = text_of(result.messages[0].content)
    assert "get_announcements(since='2026-11-13')" in text
