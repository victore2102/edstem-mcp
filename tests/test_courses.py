from datetime import date

import pytest
from conftest import enrollment, user_payload

from edstem_mcp.courses import (
    Course,
    CourseResolutionError,
    filter_courses,
    is_current,
    parse_courses,
    resolve_course,
)

TODAY = date(2026, 11, 20)


def courses() -> list[Course]:
    return parse_courses(user_payload())


def test_parse_handles_missing_feature_keys():
    public = next(c for c in courses() if c.id == 301)
    assert public.has_discussion is False  # key absent in payload, not False
    assert public.categories == ("General", "Assignments", "Announcements")


@pytest.mark.parametrize(
    ("session", "year", "today", "expected"),
    [
        ("Fall", "2026", date(2026, 11, 20), True),
        ("Fall", "2026", date(2027, 1, 5), False),
        ("Spring", "2026", date(2026, 11, 20), False),
        ("Spring", "2026", date(2026, 5, 20), True),
        ("Summer", "2026", date(2026, 5, 20), True),  # spring/summer overlap is intended
        ("Year-Round", "2025", date(2026, 11, 20), False),
        ("Semester 2", "2026", date(2026, 9, 1), True),
        ("", "2026", date(2026, 11, 20), False),
        ("Fall", "not-a-year", date(2026, 11, 20), False),
    ],
)
def test_is_current_by_term(session, year, today, expected):
    c = Course.from_enrollment(enrollment(1, "X", session=session, year=year))
    assert is_current(c, today) is expected


def test_archived_is_never_current():
    c = Course.from_enrollment(enrollment(1, "X", status="archived"))
    assert not is_current(c, TODAY)


def test_overrides_replace_date_rule():
    cs = courses()
    picked = filter_courses(cs, "current", TODAY, overrides=("301", "cs3000"))
    assert {c.id for c in picked} == {301, 401}


def test_courses_sorted_newest_term_first():
    order = [(c.year, c.session) for c in courses()]
    assert order.index(("2026", "Fall")) < order.index(("2026", "Spring"))
    fall = [c.code for c in courses() if (c.year, c.session) == ("2026", "Fall")]
    assert fall == sorted(fall, key=str.lower)


def test_override_accepts_bare_course_number():
    picked = filter_courses(courses(), "current", TODAY, overrides=("2000",))
    assert {c.id for c in picked} == {102}


def test_scopes():
    cs = courses()
    assert {c.id for c in filter_courses(cs, "current", TODAY)} == {101, 102}
    assert {c.id for c in filter_courses(cs, "active", TODAY)} == {101, 102, 201, 301}
    assert len(filter_courses(cs, "all", TODAY)) == 5


@pytest.mark.parametrize(
    ("ref", "expected_id"),
    [
        ("102", 102),
        (102, 102),
        ("CS2000", 102),
        ("cs 2000", 102),
        ("2000", 102),
        ("advanced mocking", 102),
        ("CS1000", 101),  # 101 (current) beats 201 (last spring) and 301 (public)
        ("CS3000", 401),  # only match, even though archived
    ],
)
def test_resolve(ref, expected_id):
    assert resolve_course(courses(), ref, TODAY).id == expected_id


def test_resolve_prefers_forum_when_needed():
    cs = [
        Course.from_enrollment(enrollment(1, "CS 7643 (Public)", session="Year-Round", discussion=None)),
        Course.from_enrollment(enrollment(2, "CS 7643 O01", session="Summer", status="archived")),
    ]
    assert resolve_course(cs, "CS7643", TODAY).id == 1  # non-archived wins by default
    assert resolve_course(cs, "CS7643", TODAY, needs_forum=True).id == 2


def test_resolve_no_match_points_to_list_courses():
    with pytest.raises(CourseResolutionError, match="list_courses"):
        resolve_course(courses(), "BIO 101", TODAY)


def test_resolve_ambiguous_lists_options():
    cs = [
        Course.from_enrollment(enrollment(1, "CS 5000 A")),
        Course.from_enrollment(enrollment(2, "CS 5000 B")),
    ]
    with pytest.raises(CourseResolutionError, match="more than one") as err:
        resolve_course(cs, "CS5000", TODAY)
    assert "1 = CS 5000 A" in str(err.value) and "2 = CS 5000 B" in str(err.value)
