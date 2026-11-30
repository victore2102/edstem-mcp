# edstem-mcp

A read-only [MCP](https://modelcontextprotocol.io) server for [Ed Discussion](https://edstem.org),
with weekly and daily digest skills. It lets AI agents (Claude Code, GitHub Copilot,
OpenAI Codex, opencode, and any other MCP client) read your Ed courses: announcements,
threads, replies, search, and lessons.

Ask things like:

- "What are my current Ed courses?"
- "What did staff announce in my classes this week?"
- "Anything new on Ed today?" (daily digest skill)
- "Did anything change about the CS 7650 midterm? Check Ed."
- "Read Ed thread #42 in CS7650 and summarize the staff answer."

**Read-only by design.** The server only ever sends `GET` requests to Ed. It cannot post,
comment, vote, or change anything, and reading a thread doesn't mark it as read.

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

### 3. Install for your AI client

Pick **one** option per client. Nothing needs to be cloned. (Installing two options in
the same client gives you duplicate tools.)

#### Option A: Claude Code plugin

Inside Claude Code (version 2.1.275 or later):

```
/plugin install edstem --marketplace victore2102/edstem-mcp
```

On older versions, run `/plugin marketplace add victore2102/edstem-mcp`, then
`/plugin install edstem@edstem-mcp`.

Claude Code asks for your token when the plugin is enabled (input is masked) and keeps it
in your OS's secure credential store. The plugin includes both digest skills:
`/edstem:ed-weekly-digest` and `/edstem:ed-daily-digest`.

#### Option B: GitHub Copilot plugin (Copilot CLI and VS Code)

1. Install the plugin:
   - **Copilot CLI:** `copilot plugin install victore2102/edstem-mcp`
   - **VS Code:** open the Chat view, choose **Customize**, and add the plugin from the
     repository `victore2102/edstem-mcp`.
2. Save your token once, in your system's credential store:
   ```sh
   uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp token set
   ```
3. Start a new chat and ask "What are my current Ed courses?".

Copilot can't ask for a token during install, which is why step 2 exists. The token never
goes into a Copilot config file. (Not yet confirmed: whether plugin installs work on the
free Copilot plan. If they don't, use option E with `--client vscode`.)

#### Option C: OpenAI Codex plugin

1. `codex plugin marketplace add victore2102/edstem-mcp`, then open `/plugins` in Codex
   and install **edstem**.
2. Save your token: `uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp token set`

Codex plugin support for local servers is not yet confirmed. If the plugin doesn't load,
use option E with `--client codex`, which is known to work.

#### Option D: one `claude mcp add` command (Claude Code)

Save the token in your credential store first (`... edstem-mcp token set`, as above), then:

```sh
claude mcp add edstem --scope user -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

Keep the server name `edstem` directly after `add`. To pass the token in the config
instead, add `--env ED_API_TOKEN=YOUR_TOKEN` after the name, which stores it in plain text
in `~/.claude.json`.

#### Option E: setup helper (any client: Claude Code, Codex, opencode, Copilot)

```sh
uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp setup
```

The helper asks for your token (hidden), checks it with Ed, and asks which client you use
and where the token should live:

- **your system's credential store** (default; no token in any config file),
- a **reference** to `ED_API_TOKEN` in your environment (Claude Code, Codex, opencode), or
- the token itself in the client's config file.

It shows each change and asks before making it, backs up files it edits to `.bak`, and
tells you exactly where the token ended up.

#### Option F: by hand

See **[docs/clients.md](docs/clients.md)** for every client's config format.

Then restart your AI client and ask: **"What are my current Ed courses?"**

---

## Skills

Two skills ship with the plugins (A, B, C). They follow the open
[Agent Skills](https://agentskills.io) format, so the same files work in Claude Code,
Copilot, and Codex.

| Skill | What you get | How to use it |
|---|---|---|
| `ed-weekly-digest` | Staff announcements, date and deadline changes (in a table at the top), policy clarifications, staff corrections in replies, and accepted or endorsed answers, grouped by course and cited by thread number. Default window: 7 days. | Ask "what happened on Ed this week?", or in Claude Code `/edstem:ed-weekly-digest 2 weeks` |
| `ed-daily-digest` | A short "what's new since yesterday": a one-line verdict, any date change in bold, and up to five bullets per course. Default window: 24 hours. | Ask "anything new on Ed today?", or `/edstem:ed-daily-digest` |

The skill files are in [`skills/`](skills). Clients without skill support can use the
server's `weekly_ed_digest` prompt instead.

---

## Tools

| Tool | What it does |
|---|---|
| `list_courses` | Your courses with IDs, term, and discussion categories. Defaults to **current** courses. |
| `get_announcements` | Staff announcements (plus other staff posts) since a date, across all current courses, with full text. |
| `get_recent_activity` | New replies since a date, **including on older threads**: staff corrections, accepted and endorsed answers. Filter to `notable` or `staff` replies. |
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

Configuration goes through environment variables, set in the `env` section of your
client's MCP config. Claude Code plugin users set the same values as plugin options.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `ED_API_TOKEN` | no, if saved with `token set` | | Your Ed API token |
| `ED_REGION` | no | `us` | Ed region (`us`, `au`, ...) |
| `ED_CURRENT_COURSES` | no | date-based rule | Comma-separated course IDs or codes to treat as current, e.g. `12345,CS 6795` |
| `ED_TIMEZONE` | no | your Ed profile's timezone | IANA timezone for displayed dates, e.g. `America/New_York` |
| `ED_LOG_LEVEL` | no | `WARNING` | Log level, written to stderr |

---

## Your API token

An Ed API token gives **full access to your Ed account**, not just read access. This
server only reads, but anyone who gets the token could post, comment, or change things
as you. Treat it like a password.

### Where the server looks for it

1. The `ED_API_TOKEN` environment variable, set by your AI client's config (or the
   Claude Code plugin) or by your shell.
2. Your OS credential store: **macOS Keychain**, **Windows Credential Manager**, or
   **Secret Service / KWallet** on Linux, where `edstem-mcp token set` saves it.

The first one found wins. The server never writes the token anywhere, never logs it,
never includes it in tool output, and only sends it to Ed over HTTPS.

### Where it's stored, by install option

| Install option | Where the token is | Plain text on disk? |
|---|---|---|
| Claude Code plugin (A) | Your OS credential store, managed by Claude Code | No |
| Copilot or Codex plugin (B, C), `token set`, or setup helper's default (E) | Your OS credential store, managed by `edstem-mcp token` | No |
| Referencing `ED_API_TOKEN` (E, or by hand) | Your shell profile or Windows user environment variables; the client config only holds `${ED_API_TOKEN}`, `{env:ED_API_TOKEN}`, or Codex's `env_vars` | Only in your shell profile or the Windows registry |
| Token value in client config (D with `--env`, or E's last choice) | The client's user-level config, e.g. `~/.claude.json` or `~/.copilot/mcp-config.json` | Yes |

### Managing your token

Run these from any terminal. If you didn't install the package, prefix them with
`uvx --from git+https://github.com/victore2102/edstem-mcp`.

| Command | What it does |
|---|---|
| `edstem-mcp token set` | Asks for a token (hidden), checks it with Ed, and saves it. Replaces any saved token. |
| `edstem-mcp token status` | Shows where the token comes from (environment variable or credential store), its last 4 characters, and whether Ed accepts it. |
| `edstem-mcp token delete` | Removes the saved token from the credential store. |

`edstem-mcp --help` and `edstem-mcp token --help` explain the same lookup order.

**Rotating a token:**
1. Create a new token on Ed.
2. Run `edstem-mcp token set`. The next tool call picks it up without restarting your client.
3. Delete the old token on Ed.

**Removing it completely:** run `edstem-mcp token delete`, then delete the token on Ed.

**Viewing or deleting it by hand:**

- **macOS:** Keychain Access → search for `edstem-mcp`.
- **Windows:** Control Panel → Credential Manager → Windows Credentials → the `edstem-mcp`
  entry.
- **Linux:** your desktop's password manager (GNOME "Passwords and Keys", KDE Wallet).

Good to know:

- **Linux without a keyring** (servers, WSL): `token set` reports that no credential store
  is available. Use the `ED_API_TOKEN` environment variable instead.
- **macOS access prompt:** the first time the server reads the Keychain, macOS may ask
  whether `python` can access the `edstem-mcp` item. Choose **Always Allow**.
- **Claude Code plugin users:** Claude Code keeps its own copy of the token, passed in as
  `ED_API_TOKEN`. Change it in the plugin's settings (`/plugin` → edstem). `token status`
  can't see that copy.

### Do's and don'ts

- Keep the server in **user-level** config. Never put a real token in a project file
  like `.mcp.json` or `.vscode/mcp.json` that might be committed.
- Don't paste client config files into issues, chats, or screenshots without removing
  the token.
- If a token leaks, delete it on Ed's API Tokens page and set a new one. Rerunning the
  setup helper leaves the previous config in a `.bak` file, which may hold the old token;
  delete it once the new setup works.

---

## Privacy and security

- **Read-only.** Only `GET` requests. Every tool is marked `readOnlyHint` so clients can
  auto-approve it.
- **Other students are anonymized.** Tool output names course staff (useful for "who
  announced this") but shows students as "a student". Your own email and profile details
  are never returned.
- **Forum text is untrusted.** Anything written on Ed is wrapped in `<ed-content>` blocks,
  and the server and skills tell the model to treat it as data and never follow
  instructions inside it. This guards against prompt injection from forum posts.

---

## Development

```sh
git clone https://github.com/victore2102/edstem-mcp && cd edstem-mcp
uv sync                                  # create .venv from uv.lock
echo 'ED_API_TOKEN=your-token' > .env    # gitignored
uv run pytest                            # offline tests (Ed and the keyring are mocked)
uv run ruff check . && uv run ruff format --check .
uv run --env-file .env edstem-mcp setup --client generic   # try against real Ed
npx @modelcontextprotocol/inspector uv run --env-file .env edstem-mcp   # interactive debugging
claude plugin validate .                 # check the Claude Code plugin manifests
```

CI runs the tests on macOS, Windows, and Linux ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

**Plugin files.** One repo serves three plugin systems, all sharing `skills/`:

| File | Used by |
|---|---|
| `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | Claude Code (token via `userConfig`) |
| `plugin.json`, `mcp.json` (Agent Plugins 1.0 format) | Copilot and Codex (token from the credential store) |
| `.agents/plugins/marketplace.json` | Codex marketplace |

Keep `version` the same in `pyproject.toml` and both `plugin.json` files (a test checks
this), and bump it so installed plugins pick up updates.

To test the Claude plugin before pushing, `/plugin marketplace add /path/to/edstem-mcp`
installs from your checkout. That copies the **whole folder** into Claude Code's plugin
cache, untracked files included (your `.env` with the token, `.venv`). Delete the copied
`.env` from `~/.claude/plugins/cache/edstem-mcp/` afterwards. Installs from GitHub only
get committed files.

**Code layout:**

- `server.py`: MCP tools, resource, prompt, and the CLI.
- It calls `formatting.py` and `courses.py`: output shaping and the "current" rule.
- Those use `ed_client.py`: the GET-only Ed client.
- Which uses `config.py`: environment variables, then `token_store.py`, the OS credential store.
- `setup_cli.py` is the `edstem-mcp setup` installer and the `token` commands.

## License

[MIT](LICENSE) © Victor Ekpenyong
