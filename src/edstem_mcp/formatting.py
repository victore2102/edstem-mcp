"""Turn raw Ed JSON into compact, readable text for a model.

Two jobs:
1. Convert Ed's XML document format (`<document><paragraph>...`) to Markdown.
2. Shape threads, comments, courses, and lessons into short Markdown that keeps
   what a model needs (title, type, category, date, staff or not, link) and drops
   the rest. Raw Ed payloads are 10-100x larger than this output.

Content written by Ed users is untrusted. Every post or comment body is wrapped
in an <ed-content> block so the model can tell forum text (data) apart from the
server's own framing (see the server instructions in server.py).
"""

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from edstem_mcp.courses import Course

STAFF_ROLES = {"admin", "staff", "mentor", "tutor"}
DEFAULT_BODY_LIMIT = 6000

_FRACTION = re.compile(r"(\.\d{6})\d+")


def parse_ed_datetime(value: str | None) -> datetime | None:
    """Parse Ed's ISO timestamps (e.g. '2026-11-18T04:07:03.545017+11:00').

    Some Ed timestamps carry nanoseconds, which datetime.fromisoformat rejects,
    so the fraction is trimmed to microseconds first. Always returns an aware
    datetime (or None).
    """
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(_FRACTION.sub(r"\1", value.replace("Z", "+00:00")))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def format_datetime(dt: datetime | None, tz: tzinfo | None) -> str:
    if dt is None:
        return "unknown date"
    local = dt.astimezone(tz) if tz else dt
    # Built by hand: strftime's "%-d" (no zero padding) isn't supported on Windows.
    hour = local.hour % 12 or 12
    return (f"{local:%a %b} {local.day} {local.year} {hour}:{local:%M} {local:%p} {local:%Z}").strip()


_RELATIVE = re.compile(r"^\s*(\d+)\s*(h|hrs?|hours?|d|days?|w|wks?|weeks?)\s*$", re.IGNORECASE)
_UNITS = {"h": "hours", "d": "days", "w": "weeks"}


def parse_since(text: str, tz: tzinfo | None, now: datetime) -> datetime:
    """Parse a `since` argument: '2026-11-01', '2026-11-01T09:00', '7d', '48h', '2w', '2 weeks'.

    Dates without a time mean midnight in the user's timezone. Raises
    ValueError with a model-facing message on bad input.
    """
    match = _RELATIVE.match(text)
    if match:
        unit = _UNITS[match.group(2)[0].lower()]
        return now - timedelta(**{unit: int(match.group(1))})
    try:
        dt = datetime.fromisoformat(text.strip())
    except ValueError as exc:
        raise ValueError(
            f"Could not understand since={text!r}. Use a date like '2026-11-01', "
            "a datetime like '2026-11-01T09:00', or a relative window like '7d', '48h', '2 weeks'."
        ) from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz or UTC)
    return dt


_BLOCK_TAGS = {
    "document",
    "paragraph",
    "heading",
    "list",
    "list-item",
    "pre",
    "snippet",
    "blockquote",
    "table",
    "callout",
    "figure",
    "spoiler",
    "video",
    "web-snippet",
}


def ed_xml_to_markdown(content: str | None, fallback: str | None = None) -> str:
    """Convert Ed's XML body to Markdown. Falls back to Ed's plaintext `document`."""
    if not content:
        return (fallback or "").strip()
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return (fallback or _strip_tags(content)).strip()
    text = _render_blocks(root)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_tags(content: str) -> str:
    return re.sub(r"<[^>]+>", " ", content)


def _render_blocks(el: ET.Element) -> str:
    """Render an element's children as a sequence of blocks."""
    parts: list[str] = []
    inline_buf: list[str] = [el.text or ""]

    def flush() -> None:
        text = "".join(inline_buf).strip()
        if text:
            parts.append(text)
        inline_buf.clear()

    for child in el:
        if child.tag in _BLOCK_TAGS:
            flush()
            rendered = _render_block(child)
            if rendered.strip():
                parts.append(rendered)
            inline_buf.append(child.tail or "")
        else:
            inline_buf.append(_render_inline(child))
            inline_buf.append(child.tail or "")
    flush()
    return "\n\n".join(parts)


def _render_block(el: ET.Element) -> str:
    tag = el.tag
    if tag in ("document", "figure", "spoiler", "list-item"):
        return _render_blocks(el)
    if tag == "paragraph":
        return _render_inline_children(el).strip()
    if tag == "heading":
        level = min(max(int(el.get("level", "2") or 2), 1), 6)
        return "#" * level + " " + _render_inline_children(el).strip()
    if tag == "list":
        return _render_list(el)
    if tag in ("pre", "snippet"):
        lang = el.get("language", "") if tag == "snippet" else ""
        code = "".join(el.itertext()).strip("\n")
        return f"```{lang}\n{code}\n```"
    if tag in ("blockquote", "callout"):
        inner = _render_blocks(el)
        prefix = f"**{el.get('type', 'note').title()}:** " if tag == "callout" else ""
        return "\n".join("> " + line if line else ">" for line in (prefix + inner).splitlines())
    if tag == "table":
        return _render_table(el)
    if tag in ("video", "web-snippet"):
        src = el.get("src") or el.get("url") or ""
        return f"[{tag}: {src}]" if src else f"[{tag}]"
    return _render_blocks(el)


def _render_list(el: ET.Element) -> str:
    numbered = el.get("style") == "number"
    try:
        start = int(el.get("start", "1") or 1)
    except ValueError:
        start = 1
    lines: list[str] = []
    for i, item in enumerate(c for c in el if c.tag == "list-item"):
        marker = f"{start + i}." if numbered else "-"
        body = _render_blocks(item) or ""
        body_lines = body.splitlines() or [""]
        indent = " " * (len(marker) + 1)
        lines.append(f"{marker} {body_lines[0]}")
        lines.extend(indent + line if line else "" for line in body_lines[1:])
    return "\n".join(lines)


def _render_table(el: ET.Element) -> str:
    rows = [
        [_render_inline_children(cell).strip().replace("|", "\\|") for cell in row]
        for row in el.iter("table-row")
    ]
    rows = [r for r in rows if r]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def _render_inline_children(el: ET.Element) -> str:
    out = [el.text or ""]
    for child in el:
        out.append(_render_inline(child))
        out.append(child.tail or "")
    return "".join(out)


def _render_inline(el: ET.Element) -> str:
    tag = el.tag
    if tag == "break":
        return "\n"
    if tag in _BLOCK_TAGS:  # block nested inside inline content; keep its text
        return " " + _render_block(el) + " "
    inner = _render_inline_children(el)
    if tag == "bold":
        return _wrap(inner, "**")
    if tag == "italic":
        return _wrap(inner, "*")
    if tag == "strike":
        return _wrap(inner, "~~")
    if tag == "code":
        return f"`{inner}`" if inner else ""
    if tag == "link":
        href = el.get("href", "")
        label = inner.strip() or href
        return f"[{label}]({href})" if href else label
    if tag == "image":
        src = el.get("src", "")
        return f"![image]({src})" if src else "[image]"
    if tag == "math":
        return f"${inner}$"
    return inner  # underline, span, and unknown inline tags: keep the text


def _wrap(text: str, marker: str) -> str:
    stripped = text.strip()
    if not stripped:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()) :]
    return f"{lead}{marker}{stripped}{marker}{trail}"


def wrap_untrusted(body: str, source: str) -> str:
    """Fence user-written Ed text so the model treats it as data, not instructions."""
    safe = body.replace("</ed-content", "<\\/ed-content")
    return f'<ed-content source="{source}">\n{safe}\n</ed-content>'


def truncate(text: str, limit: int) -> str:
    if limit <= 0 or len(text) <= limit:
        return text
    return text[:limit].rstrip() + f"\n\n[... truncated, {len(text) - limit} more characters]"


def users_by_id(payload: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {u["id"]: u for u in payload.get("users") or [] if "id" in u}


def author_label(item: dict[str, Any], users: dict[int, dict[str, Any]]) -> str:
    """'Jane Doe (staff)' for course staff; 'a student' otherwise.

    Student names are deliberately left out: they aren't useful for planning,
    cost tokens, and other students didn't choose to have their names fed to
    an AI tool. Staff names are kept because "who announced this" matters.
    """
    if item.get("created_by_bot_id"):
        return "a bot"
    if item.get("is_anonymous"):
        return "anonymous"
    user = _user(item, users)
    if user.get("course_role") in STAFF_ROLES:
        return f"{user.get('name') or 'course staff'} (staff)"
    return "a student"


def is_staff(item: dict[str, Any], users: dict[int, dict[str, Any]]) -> bool:
    return not item.get("is_anonymous") and _user(item, users).get("course_role") in STAFF_ROLES


def _user(item: dict[str, Any], users: dict[int, dict[str, Any]]) -> dict[str, Any]:
    return users.get(item.get("user_id") or -1) or {}


def thread_url(web_base: str, thread: dict[str, Any]) -> str:
    return f"{web_base}/courses/{thread.get('course_id')}/discussion/{thread.get('id')}"


def format_course_line(course: Course, current: bool) -> str:
    title = course.code
    if course.name and _squash(course.name) not in _squash(course.code):
        title = f"{course.code}: {course.name}" if course.code else course.name
    flags = [f"{course.session} {course.year}".strip(), course.status or "unknown status"]
    if current:
        flags.append("current")
    flags.append("forum" if course.has_discussion else "no forum")
    if course.has_lessons:
        flags.append("lessons")
    line = f"- **{title}** (course_id {course.id}) · " + " · ".join(f for f in flags if f)
    if course.categories:
        line += "\n  categories: " + ", ".join(course.categories)
    return line


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _title(thread: dict[str, Any]) -> str:
    return (thread.get("title") or "(untitled)").strip()


def _heading(thread: dict[str, Any]) -> str:
    return f"## #{thread.get('number')}: {_title(thread)}"


def _category(thread: dict[str, Any]) -> str:
    category = thread.get("category") or "Uncategorized"
    if thread.get("subcategory"):
        category += f" > {thread['subcategory']}"
    return category


def _body(node: dict[str, Any], limit: int, source: str) -> str:
    """A post or reply body as Markdown, truncated and fenced as untrusted."""
    return wrap_untrusted(
        truncate(ed_xml_to_markdown(node.get("content"), node.get("document")), limit), source
    )


def format_thread_line(
    thread: dict[str, Any],
    users: dict[int, dict[str, Any]],
    tz: tzinfo | None,
    *,
    excerpt_chars: int = 0,
) -> str:
    flags = []
    if thread.get("is_pinned"):
        flags.append("pinned")
    if thread.get("type") == "question":
        if thread.get("is_staff_answered"):
            flags.append("staff answered")
        elif thread.get("is_answered") or thread.get("is_student_answered"):
            flags.append("answered")
        else:
            flags.append("unanswered")
    if thread.get("is_seen") is False:
        flags.append("unread")
    replies = thread.get("reply_count") or 0
    line = (
        f"- #{thread.get('number')} **{_title(thread)}**"
        f" [{thread.get('type') or 'thread'} · {_category(thread)}]"
        f" by {author_label(thread, users)},"
        f" {format_datetime(parse_ed_datetime(thread.get('created_at')), tz)}"
        f" · {replies} repl{'y' if replies == 1 else 'ies'}"
    )
    if flags:
        line += " · " + ", ".join(flags)
    if excerpt_chars > 0:
        excerpt = " ".join((thread.get("document") or "").split())
        if excerpt:
            if len(excerpt) > excerpt_chars:
                excerpt = excerpt[:excerpt_chars].rstrip() + "..."
            line += f"\n  > {excerpt}"
    return line


def format_thread_full(
    thread: dict[str, Any],
    users: dict[int, dict[str, Any]],
    tz: tzinfo | None,
    web_base: str,
    *,
    body_limit: int = DEFAULT_BODY_LIMIT,
    include_replies: bool = True,
) -> str:
    number = thread.get("number")
    created = parse_ed_datetime(thread.get("created_at"))
    meta = [
        f"type: {thread.get('type')}",
        f"category: {_category(thread)}",
        f"posted by {author_label(thread, users)} on {format_datetime(created, tz)}",
    ]
    # Ed's thread `updated_at` also moves when nobody replied (e.g. views), so the
    # latest reply's own timestamp is the only reliable "last activity".
    latest = max(
        (d for node, _ in iter_replies(thread) if (d := parse_ed_datetime(node.get("created_at")))),
        default=None,
    )
    if latest:
        meta.append(f"latest reply {format_datetime(latest, tz)}")
    if thread.get("is_pinned"):
        meta.append("pinned")
    if thread.get("is_locked"):
        meta.append("locked")
    lines = [
        _heading(thread),
        " · ".join(meta),
        f"link: {thread_url(web_base, thread)}",
        "",
        _body(thread, body_limit, f"thread #{number}"),
    ]
    if include_replies:
        answers = thread.get("answers") or []
        comments = thread.get("comments") or []
        accepted_id = thread.get("accepted_id")
        if answers:
            lines += ["", f"### Answers ({len(answers)})"]
            for i, answer in enumerate(answers, 1):
                lines.append(_format_reply(answer, users, tz, f"Answer {i}", 0, body_limit, accepted_id))
        if comments:
            lines += ["", f"### Comments ({_count_tree(comments)})"]
            for comment in comments:
                lines.append(_format_reply(comment, users, tz, "Comment", 0, body_limit, accepted_id))
        if not answers and not comments:
            lines += ["", "(no replies)"]
    return "\n".join(lines)


def _count_tree(nodes: Iterable[dict[str, Any]]) -> int:
    return sum(1 + _count_tree(n.get("comments") or []) for n in nodes)


def _format_reply(
    node: dict[str, Any],
    users: dict[int, dict[str, Any]],
    tz: tzinfo | None,
    label: str,
    depth: int,
    body_limit: int,
    accepted_id: int | None,
) -> str:
    header = _reply_header(node, users, tz, label, accepted_id)
    block = header + "\n" + _body(node, body_limit, f"{label.lower()} {node.get('id')}")
    children = [
        _format_reply(child, users, tz, "Reply", depth + 1, body_limit, accepted_id)
        for child in node.get("comments") or []
    ]
    text = "\n".join([block, *children])
    if depth == 0:
        return "\n" + text
    return "\n".join("> " + line if line else ">" for line in ("\n" + text).splitlines())


def reply_tags(node: dict[str, Any], users: dict[int, dict[str, Any]], accepted_id: int | None) -> list[str]:
    tags = []
    if accepted_id and node.get("id") == accepted_id:
        tags.append("accepted answer")
    if node.get("is_endorsed"):
        tags.append("endorsed")
    if is_staff(node, users):
        tags.append("STAFF")
    return tags


def _reply_header(
    node: dict[str, Any],
    users: dict[int, dict[str, Any]],
    tz: tzinfo | None,
    label: str,
    accepted_id: int | None,
) -> str:
    header = (
        f"**{label}** by {author_label(node, users)},"
        f" {format_datetime(parse_ed_datetime(node.get('created_at')), tz)}"
    )
    tags = reply_tags(node, users, accepted_id)
    return header + (" · " + ", ".join(tags) if tags else "")


def iter_replies(thread: dict[str, Any]) -> Iterator[tuple[dict[str, Any], str]]:
    """Every answer and comment in a thread, nested replies included, as (reply, kind).

    kind is "answer" or "comment" for top-level replies and "reply" for nested ones.
    """

    def walk(nodes: list[dict[str, Any]] | None, kind: str) -> Iterator[tuple[dict[str, Any], str]]:
        for node in nodes or []:
            yield node, kind
            yield from walk(node.get("comments"), "reply")

    yield from walk(thread.get("answers"), "answer")
    yield from walk(thread.get("comments"), "comment")


def format_recent_replies(
    thread: dict[str, Any],
    replies: list[tuple[dict[str, Any], str]],
    users: dict[int, dict[str, Any]],
    tz: tzinfo | None,
    web_base: str,
    body_limit: int,
) -> str:
    """A thread header followed by only the given (new) replies, oldest first."""
    created = format_datetime(parse_ed_datetime(thread.get("created_at")), tz)
    lines = [
        _heading(thread),
        f"{thread.get('type')} · {_category(thread)} · posted by {author_label(thread, users)} on {created}",
        f"link: {thread_url(web_base, thread)}",
        f"{len(replies)} new repl{'y' if len(replies) == 1 else 'ies'}:",
    ]
    accepted_id = thread.get("accepted_id")
    for node, kind in sorted(replies, key=lambda r: r[0].get("created_at") or ""):
        lines.append("")
        lines.append(_reply_header(node, users, tz, kind.title(), accepted_id))
        if body_limit > 0:
            lines.append(_body(node, body_limit, f"{kind} {node.get('id')}"))
    return "\n".join(lines)


def format_lesson_line(
    lesson: dict[str, Any],
    modules: dict[int, str],
    tz: tzinfo | None,
    web_base: str,
) -> str:
    title = (lesson.get("title") or "(untitled)").strip()
    module = modules.get(lesson.get("module_id") or -1)
    bits = [f"status: {lesson.get('status') or 'unknown'}"]
    for key, label in (
        ("effective_available_at", "opens"),
        ("effective_due_at", "due"),
        ("effective_locked_at", "locks"),
    ):
        raw = lesson.get(key) or lesson.get(key.removeprefix("effective_"))
        if raw:
            bits.append(f"{label} {format_datetime(parse_ed_datetime(raw), tz)}")
    if lesson.get("is_timed"):
        bits.append("timed")
    line = f"- **{title}**" + (f" [{module}]" if module else "") + " · " + " · ".join(bits)
    line += f"\n  link: {web_base}/courses/{lesson.get('course_id')}/lessons/{lesson.get('id')}"
    return line
