# Tool reference

Every tool is read-only, annotated `readOnlyHint: true`, `destructiveHint: false`,
`idempotentHint: true`, `openWorldHint: true`. Every tool returns Markdown text.

Arguments named `course` accept any of:

- a numeric course ID: `"12345"`
- a course code, with or without spaces: `"CS7650"`, `"cs 7650"`
- a bare course number: `"7650"`
- a word from the course name: `"natural language"`

When several courses match, the server prefers (for forum tools) one with a forum, then a
current one, then a non-archived one, then the newest year. If it still can't decide, the
error lists the candidates with their IDs.

`since` arguments accept `"2026-11-01"` (midnight in your timezone), `"2026-11-01T09:00"`,
or a relative window: `"48h"`, `"7d"`, `"2w"`, or spelled out (`"2 weeks"`, `"14 days"`, `"12 hours"`).

All dates are shown in your Ed profile's timezone, or `ED_TIMEZONE` if set.

---

## `list_courses`

Your Ed courses with IDs, term, status, and discussion categories.

| Argument | Type | Default | Notes |
|---|---|---|---|
| `scope` | `"current"` \| `"active"` \| `"all"` | `"current"` | `current`: this term's courses. `active`: everything not archived. `all`: every enrollment. |

Example output:

```
Today is Fri Nov 20 2026 (CST). 2 of 6 courses match scope='current'. Current means: term (year + session) includes today and not archived.

- **CS 7650 Natural Language Processing (Fall 2026)** (course_id 12345) · Fall 2026 · active · current · forum
  categories: Announcements, General, Lectures, Assignments, Exams, Other
```

---

## `get_announcements`

Staff announcements, and optionally other posts by staff, since a date, with their full
text. This is the main "what changed?" tool.

| Argument | Type | Default | Notes |
|---|---|---|---|
| `since` | string | `"7d"` | See `since` formats above |
| `course` | string \| null | null | Omit to cover every current course |
| `include_staff_posts` | bool | `true` | Also include non-announcement threads written by staff (admin, staff, tutor, or mentor role) |
| `max_per_course` | int 1–50 | `20` | |
| `body_chars` | int 0–20000 | `2000` | Characters of each body to include. `0` returns title lines only. |

Covers threads *created* since the date. To find staff corrections made in replies to
older threads, use `get_thread` on the threads in question.

---

## `get_recent_activity`

New replies (answers, comments, and nested replies) posted since a date, **including on
threads created before that date**. `get_announcements` only covers new threads, so use
this to catch a staff correction under last week's post, or a newly accepted answer.

| Argument | Type | Default | Notes |
|---|---|---|---|
| `since` | string | `"24h"` | See `since` formats above |
| `course` | string \| null | null | Omit to cover every current course |
| `replies` | `"all"` \| `"notable"` \| `"staff"` | `"all"` | `notable` = staff replies, endorsed replies, and accepted answers |
| `max_threads` | int 1–50 | `20` | Threads per course to open and check |
| `body_chars` | int 0–20000 | `1500` | Characters of each reply. `0` returns reply headers only. |

How it works: Ed can't sort threads by latest reply, and a thread's `updated_at` also
changes when nobody replied (for example, after views). The tool:

1. Lists the newest 300 threads.
2. Keeps those with replies and an `updated_at` inside the window.
3. Opens the most recently updated ones, up to `max_threads`.
4. Reports only replies whose own timestamp is inside the window.

Threads with staff, endorsed, or accepted replies are listed first. The output says when
it hit `max_threads`, or when older threads weren't scanned. Opening threads this way
doesn't mark them as read on Ed.

Size and speed, measured on two real courses: a 7-day window with `replies="notable"`
and `max_threads=50` took about 7 seconds and returned about 20 KB of text.

---

## `list_threads`

A course's threads, newest first. Ed always lists pinned threads first.

| Argument | Type | Default | Notes |
|---|---|---|---|
| `course` | string | required | |
| `filter` | `"all"` \| `"unread"` \| `"unanswered"` \| `"unresolved"` \| `"starred"` \| `"watching"` \| `"mine"` | `"all"` | Ed's built-in feed filters, applied by Ed |
| `category` | string \| null | null | Must be one of the course's categories (case-insensitive). The error lists valid names. |
| `thread_type` | `"announcement"` \| `"question"` \| `"post"` \| null | null | Filtered by this server, since Ed ignores it |
| `since` | string \| null | null | Filtered by this server |
| `pinned_only` | bool | `false` | |
| `limit` | int 1–50 | `20` | |
| `offset` | int ≥ 0 | `0` | The output says which `offset` to use for the next page |
| `include_excerpt` | bool | `true` | Adds the first ~160 characters of each body |

Each line shows the #number, title, type, category, author (staff named, students shown
as "a student"), date, reply count, and flags (`pinned`, `unread`, `staff answered`,
`unanswered`).

When `thread_type`, `since`, or `pinned_only` is set, the server scans up to the newest
300 threads and says so if it stopped before the end.

---

## `get_thread`

One thread in full: body, answers, and nested comments. The accepted answer, endorsed
replies, and staff replies are labeled.

| Argument | Type | Default | Notes |
|---|---|---|---|
| `thread` | string | required | `"42"`, `"#42"`, or a full URL like `https://edstem.org/us/courses/12345/discussion/1234567` |
| `course` | string \| null | null | Required with a #number. Not needed with a URL. |
| `include_replies` | bool | `true` | |

Bodies longer than 6000 characters are truncated, with a note saying how much was cut.
The header line shows when the newest reply was posted ("latest reply ..."). It uses the
replies' own timestamps, because Ed's thread `updated_at` also changes when nobody replied.

---

## `search_threads`

Ed's own full-text search within a course.

| Argument | Type | Default |
|---|---|---|
| `course` | string | required |
| `query` | string | required |
| `limit` | int 1–50 | `10` |
| `offset` | int ≥ 0 | `0` |

The output includes Ed's total match count and the next `offset`.

---

## `list_lessons`

A course's Ed Lessons in module order, with status (`unattempted`, `attempted`,
`completed`), open, due, and lock dates when the course sets them, and a link. Hidden
lessons are skipped.

| Argument | Type | Default |
|---|---|---|
| `course` | string | required |

---

## Resource: `ed://courses/{course_id}/threads/{number}`

The same Markdown as `get_thread`, exposed as an MCP resource. Clients that support
resources let you attach a thread to the conversation directly, e.g. with `@` in Claude
Code.

## Prompt: `weekly_ed_digest`

| Argument | Default |
|---|---|
| `since` | `"7d"` |

Tells the model to gather announcements across your current courses, check replies on
anything about deadlines or policy, and report changes per course with due-date changes at
the top. In Claude Code it shows up as `/mcp__edstem__weekly_ed_digest`.
