"""Course selection: deciding which courses are "current", and resolving the
loose course names a model passes in ("CS7650", "nlp", "12345") to a course.

Ed's own `status: "active"` is not enough. Last semester's courses and
year-round public-access courses also report "active". So "current" is our own
rule, based on the course's `year` and `session` compared to today's date.
Users can override it with ED_CURRENT_COURSES.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

CourseScope = Literal["current", "active", "all"]

# Calendar windows (month, day) for each session name Ed uses. The windows
# overlap on purpose: in May, a late-ending spring course and an early summer
# course are both current. A course is current when today falls inside its
# window for the course's year.
SESSION_WINDOWS: dict[str, tuple[tuple[int, int], tuple[int, int]]] = {
    "winter": ((1, 1), (3, 31)),
    "spring": ((1, 1), (5, 31)),
    "summer": ((5, 1), (8, 31)),
    "fall": ((8, 1), (12, 31)),
    "autumn": ((8, 1), (12, 31)),
    # Southern-hemisphere style names (Ed is widely used in Australia)
    "semester 1": ((2, 1), (7, 15)),
    "semester 2": ((7, 1), (12, 15)),
    "term 1": ((1, 15), (4, 30)),
    "term 2": ((4, 15), (7, 31)),
    "term 3": ((7, 15), (10, 31)),
    "term 4": ((10, 1), (12, 31)),
}


@dataclass(frozen=True)
class Course:
    id: int
    code: str
    name: str
    year: str
    session: str
    status: str
    role: str
    has_discussion: bool
    has_lessons: bool
    categories: tuple[str, ...]
    last_active: str | None

    @classmethod
    def from_enrollment(cls, enrollment: dict[str, Any]) -> Course:
        """Build from one entry of GET /user's `courses` list.

        Ed omits keys instead of sending false (public-access courses have no
        `features.discussion` key at all), so every read uses .get().
        """
        course = enrollment.get("course") or {}
        features = course.get("features") or {}
        discussion_settings = (course.get("settings") or {}).get("discussion") or {}
        categories = tuple(
            c.get("name", "") for c in discussion_settings.get("categories") or [] if c.get("name")
        )
        return cls(
            id=int(course["id"]),
            code=(course.get("code") or "").strip(),
            name=(course.get("name") or "").strip(),
            year=str(course.get("year") or ""),
            session=(course.get("session") or "").strip(),
            status=course.get("status") or "",
            role=(enrollment.get("role") or {}).get("role") or "",
            has_discussion=bool(features.get("discussion", False)),
            has_lessons=bool(features.get("lessons", False)),
            categories=categories,
            last_active=enrollment.get("last_active"),
        )

    @property
    def label(self) -> str:
        """Short human label, e.g. 'CS 7650 Natural Language Processing (Fall 2026)'."""
        return self.code or self.name or str(self.id)


def parse_courses(user_payload: dict[str, Any]) -> list[Course]:
    return [Course.from_enrollment(e) for e in user_payload.get("courses") or []]


def is_in_session(course: Course, today: date) -> bool:
    """True when `today` falls inside the course's session window."""
    try:
        year = int(course.year)
    except ValueError:
        return False
    window = SESSION_WINDOWS.get(course.session.lower())
    if window is None:
        # Unknown session names ("Year-Round", "Q3", custom strings) are never
        # automatically current. Use ED_CURRENT_COURSES to include them.
        return False
    (start_m, start_d), (end_m, end_d) = window
    return date(year, start_m, start_d) <= today <= date(year, end_m, end_d)


def is_current(course: Course, today: date, overrides: tuple[str, ...] = ()) -> bool:
    """Current = explicitly listed in overrides, OR (not archived AND in session)."""
    if overrides:
        return any(_matches_override(course, o) for o in overrides)
    return course.status != "archived" and is_in_session(course, today)


def filter_courses(
    courses: list[Course],
    scope: CourseScope,
    today: date,
    overrides: tuple[str, ...] = (),
) -> list[Course]:
    if scope == "all":
        return list(courses)
    if scope == "active":
        return [c for c in courses if c.status != "archived"]
    return [c for c in courses if is_current(c, today, overrides)]


class CourseResolutionError(Exception):
    """The course reference didn't match exactly one course. Message is model-facing."""


def resolve_course(
    courses: list[Course],
    ref: str | int,
    today: date,
    overrides: tuple[str, ...] = (),
    *,
    needs_forum: bool = False,
) -> Course:
    """Turn a loose reference into one Course.

    Accepts a numeric course ID, a course code with or without spaces
    ("CS7650", "cs 7650"), a bare course number ("7650"), or a word from the
    name ("natural language"). When several courses match, prefer ones with a
    forum (if `needs_forum`), then current ones, then non-archived ones, then
    the most recent year.
    """
    text = str(ref).strip()
    if not text:
        raise CourseResolutionError("No course given. Call list_courses to see options.")

    if text.isdigit():
        by_id = [c for c in courses if c.id == int(text)]
        if by_id:
            return by_id[0]

    needle = _normalize(text)
    matches = [c for c in courses if needle and needle in _normalize(c.code + " " + c.name)]
    if not matches:
        raise CourseResolutionError(
            f"No enrolled course matches {text!r}. Call list_courses with "
            "scope='all' to see every course and its ID."
        )
    if needs_forum:
        with_forum = [c for c in matches if c.has_discussion]
        matches = with_forum or matches
    if len(matches) == 1:
        return matches[0]

    for narrower in (
        [c for c in matches if is_current(c, today, overrides)],
        [c for c in matches if c.status != "archived"],
    ):
        if len(narrower) == 1:
            return narrower[0]
        if narrower:
            matches = narrower
            break

    years = {c.year for c in matches}
    if len(years) > 1:
        newest = max(years)
        newest_matches = [c for c in matches if c.year == newest]
        if len(newest_matches) == 1:
            return newest_matches[0]
        matches = newest_matches

    options = "; ".join(f"{c.id} = {c.label} ({c.session} {c.year})" for c in matches)
    raise CourseResolutionError(
        f"{text!r} matches more than one course: {options}. Pass the numeric course ID."
    )


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _matches_override(course: Course, override: str) -> bool:
    override = override.strip()
    if override.isdigit():
        return course.id == int(override)
    needle = _normalize(override)
    return bool(needle) and needle in _normalize(course.code + " " + course.name)
