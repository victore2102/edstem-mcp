# edstem-mcp

A read-only [MCP](https://modelcontextprotocol.io) server for [Ed Discussion](https://edstem.org).
It lets AI coding agents (Claude Code, OpenAI Codex, opencode, GitHub Copilot, and any
other MCP client) read your Ed courses: announcements, discussion threads, comments,
search, and lessons.

Ask things like:

- "What are my current Ed courses?"
- "What did staff announce in my classes this week?"
- "Did anything change about the CS 7650 midterm? Check Ed."
- "Read Ed thread #42 in CS7650 and summarize the staff answer."
- "Any unanswered questions in the Projects category?"

**Read-only by design.** The server only ever sends `GET` requests to Ed. It cannot post,
comment, vote, or change anything.

> Ed's API is not officially documented. This project uses the same API Ed's web app
> uses, with your personal API token. It could break if Ed changes that API.

---

## Quick start

### 1. Install uv

The server runs with [`uv`](https://docs.astral.sh/uv/). It installs the right Python
version automatically, so you don't need Python set up yourself.

- **macOS / Linux:** `curl -LsSf https://astral.sh/uv/install.sh | sh`
- **Windows (PowerShell):** `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

### 2. Get your Ed API token

1. Sign in to Ed and open **Settings → API Tokens**
   ([edstem.org/us/settings/api-tokens](https://edstem.org/us/settings/api-tokens);
   use `/au/` instead of `/us/` for Australian accounts).
2. Create a token and copy it.

Treat the token like a password. It can do anything you can do on Ed. This server only
reads, but anyone holding your token could also post as you. If it ever leaks, delete it
on that same page and create a new one.

### 3. Add the server to your AI client

Pick **one** of these. Nothing needs to be cloned; each option downloads the server from
this repo. (Installing two of them in the same client gives you duplicate tools.)

#### Option A: Claude Code plugin (recommended for Claude Code)

Inside Claude Code (version 2.1.275 or later), run:

```
/plugin install edstem --marketplace victore2102/edstem-mcp
```

On older versions, add the marketplace first:

```
/plugin marketplace add victore2102/edstem-mcp
/plugin install edstem@edstem-mcp
```

From a terminal, the same steps are `claude plugin marketplace add victore2102/edstem-mcp`
and `claude plugin install edstem@edstem-mcp`.

When the plugin is enabled, Claude Code asks for your Ed API token. Input is masked, and
the token goes into your operating system's secure credential store rather than a
settings file. This is the only option that keeps the token out of plain-text files.
Claude Code also asks for the optional settings (region, current courses, timezone);
leave them as they are unless you need them.

#### Option B: one `claude mcp add` command (Claude Code)

```sh
claude mcp add edstem --scope user --env ED_API_TOKEN=YOUR_TOKEN \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

This stores the token in plain text in `~/.claude.json`. Typing the token on the
command line also saves it in your shell history. To avoid both, set `ED_API_TOKEN` in
your environment first ([how](#keeping-the-token-out-of-config-files)) and reference it
instead. Keep the single quotes so your shell passes the text through unchanged:

```sh
claude mcp add edstem --scope user --env 'ED_API_TOKEN=${ED_API_TOKEN}' \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

Keep the server name `edstem` directly after `add`. `--env` accepts several values, so a
name placed after it would be read as another variable.

#### Option C: setup helper (any client: Claude Code, Codex, opencode, Copilot)

```sh
uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp setup
```

The helper:

1. asks for your token (input is hidden), or offers to use `ED_API_TOKEN` if it's already
   set in your environment,
2. checks the token with Ed and lists your current courses,
3. asks which AI client you use and adds the server to it. If the token came from your
   environment and the client supports it (Claude Code, Codex, opencode), it offers to
   **reference** the variable so the token value is never written to a config file.
   It shows you each change and asks before making it, backs up any file it edits to
   `.bak`, and tells you exactly which file holds the token.

#### Option D: by hand

See **[docs/clients.md](docs/clients.md)** for the config format of every client.

Then restart your AI client and ask: **"What are my current Ed courses?"**

---

## Tools

| Tool | What it does |
|---|---|
| `list_courses` | Your courses with IDs, term, and discussion categories. Defaults to **current** courses. |
| `get_announcements` | Staff announcements (plus other staff posts) since a date, across all current courses, with full text. |
| `list_threads` | A course's threads, filterable by unread/unanswered/unresolved, category, type, date, pinned. |
| `get_thread` | One thread in full, including answers and nested comments. Accepts `#number` or an Ed URL. |
| `search_threads` | Ed's full-text search within a course. |
| `list_lessons` | A course's Ed Lessons with status and open/due dates. |

Also available:

- **Resource template:** `ed://courses/{course_id}/threads/{number}`, to attach a thread as context.
- **Prompt:** `weekly_ed_digest`, a "what changed on Ed since X" summary across your courses.

Full reference with every argument: **[docs/tools.md](docs/tools.md)**.

### What counts as a "current" course?

Ed marks old semesters and year-round public courses as `active`, so the server decides
"current" by term instead. A course is current when it isn't archived and today falls
inside its session (Spring: Jan–May, Summer: May–Aug, Fall: Aug–Dec, plus Winter and
semester/term names). If that guess is wrong for your school, list your courses explicitly
with `ED_CURRENT_COURSES` (see below).

---

## Configuration

All configuration goes through environment variables, set in the `env` section of your
client's MCP config. Plugin users set the same values as plugin options instead.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `ED_API_TOKEN` | yes | | Your Ed API token |
| `ED_REGION` | no | `us` | Ed region (`us`, `au`, ...) |
| `ED_CURRENT_COURSES` | no | date-based rule | Comma-separated course IDs or codes to treat as current, e.g. `12345,CS 6795` |
| `ED_TIMEZONE` | no | your Ed profile's timezone | IANA timezone for displayed dates, e.g. `America/New_York` |
| `ED_LOG_LEVEL` | no | `WARNING` | Log level, written to stderr |

---

## Your API token: where it's stored and how it's used

An Ed API token gives **full access to your Ed account**, not just read access. This
server only reads, but anyone who gets the token could post, comment, or change things
as you. Treat it like a password.

### Where it's stored

The server itself never stores the token. It lives wherever your install method puts it:

| Install method | Where the token is | Plain text on disk? |
|---|---|---|
| Claude Code plugin (option A) | Your OS's secure credential store, managed by Claude Code | No |
| `claude mcp add` with the value (option B) | `~/.claude.json` | Yes |
| Setup helper, storing the value (option C) | The client's user-level config: `~/.claude.json`, `~/.codex/config.toml`, `~/.copilot/mcp-config.json`, or `~/.config/opencode/opencode.json`. The helper prints which one. | Yes |
| Referencing `ED_API_TOKEN` (options B and C, or by hand) | Only your environment: your shell profile, or Windows user environment variables. The client config holds just `${ED_API_TOKEN}`, `{env:ED_API_TOKEN}`, or Codex's `env_vars = ["ED_API_TOKEN"]`. | Only in your shell profile or the Windows registry |

Plain text in a user-level config file is how most local MCP servers handle tokens, and
it's reasonable on a personal computer. These files live in your home folder, and on
macOS and Linux the setup helper makes any file it writes readable only by you. Even so,
a backup tool, a synced dotfiles repo, or a pasted screenshot of the config can expose
the token. Referencing an environment variable keeps the token in one place, out of
every client's config, and the plugin keeps it off disk in plain text entirely.

### How it's used

1. Your AI client starts the server as a local child process and passes the token to that
   process as the environment variable `ED_API_TOKEN`.
2. The server sends it only to Ed, as an `Authorization` header over HTTPS
   (`https://us.edstem.org/api`, or your region's equivalent).
3. It is never logged, never included in tool output, and never shown to the AI model.
   The server never writes it to disk.

### Keeping the token out of config files

Set `ED_API_TOKEN` once in your environment, then reference it from client config
(options B or C do this for you).

- **macOS / Linux:** open your shell profile (`~/.zshrc` on macOS, often `~/.bashrc` on
  Linux) in an editor and add `export ED_API_TOKEN="your-token"`. Using an editor keeps
  the token out of your shell history. Open a new terminal afterwards.
- **Windows:** search for "Edit environment variables for your account" and add
  `ED_API_TOKEN`, or run `setx ED_API_TOKEN "your-token"` in PowerShell. Apps started
  after that see it.

A client can only pass on a variable it can see. On macOS, an app started from the Dock
or Finder may not load your shell profile, so start the client from a terminal if the
server reports that the token is missing or "arrived as the literal text". Copilot's
docs don't document variable references, so for Copilot store the value.

### Do's and don'ts

- Keep the server in **user-level** config. Never put a real token in a project file
  like `.mcp.json` or `.vscode/mcp.json` that might be committed.
- Don't paste client config files into issues, chats, or screenshots without removing
  the token.
- If a token leaks, delete it on Ed's API Tokens page, create a new one, and rerun your
  install option. Rerunning the setup helper leaves the previous config in a `.bak` file,
  which may hold the old token; delete it once the new setup works.

---

## Privacy and security

- **Read-only.** Only `GET` requests. Every tool is marked `readOnlyHint` so clients can
  auto-approve it.
- **Other students are anonymized.** Tool output names course staff (useful for "who
  announced this") but shows students as "a student". Your own email and profile details
  are never returned.
- **Forum text is untrusted.** Anything written on Ed is wrapped in `<ed-content>` blocks,
  and the server tells the model to treat it as data and never follow instructions inside
  it. This guards against prompt injection from forum posts.

---

## Development

```sh
git clone https://github.com/victore2102/edstem-mcp && cd edstem-mcp
uv sync                                  # create .venv from uv.lock
echo 'ED_API_TOKEN=your-token' > .env    # gitignored
uv run pytest                            # offline tests (Ed is mocked)
uv run ruff check . && uv run ruff format --check .
uv run --env-file .env edstem-mcp setup --client generic   # try against real Ed
npx @modelcontextprotocol/inspector uv run --env-file .env edstem-mcp   # interactive debugging
claude plugin validate .                 # check the Claude Code plugin manifests
```

The repo is also its own Claude Code marketplace: `.claude-plugin/marketplace.json` lists
one plugin whose source is the repo root, and `.claude-plugin/plugin.json` defines the
plugin's options and the MCP server it runs. Bump `version` in both `pyproject.toml` and
`plugin.json` together so installed plugins pick up updates.

To test the plugin before pushing, `/plugin marketplace add /path/to/edstem-mcp` installs
from your checkout. That copies the **whole folder** into Claude Code's plugin cache,
untracked files included (your `.env` with the token, `.venv`). Delete the copied `.env`
from `~/.claude/plugins/cache/edstem-mcp/` afterwards. Installs from GitHub only get
committed files.

Code layout: `server.py` (MCP tools, resource, prompt, CLI) → `formatting.py` /
`courses.py` (output shaping, "current" rule) → `ed_client.py` (GET-only Ed client) →
`config.py` (environment variables). `setup_cli.py` is the `edstem-mcp setup` installer.
