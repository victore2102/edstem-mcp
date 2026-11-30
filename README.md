# edstem-mcp

A read-only [MCP](https://modelcontextprotocol.io) server for [Ed Discussion](https://edstem.org),
with weekly and daily digest skills, for **Claude Code**, **GitHub Copilot**, and **OpenAI Codex**.
It lets your AI assistant read your Ed courses: announcements, threads, replies, search, and
lessons.

Ask things like:

- "What are my current Ed courses?"
- "What did staff announce in my classes this week?"
- "Anything new on Ed today?"
- "Did anything change about the CS 7650 midterm? Check Ed."
- "Read Ed thread #42 in CS7650 and summarize the staff answer."

**Read-only by design.** The server only ever sends `GET` requests to Ed. It cannot post,
comment, vote, or change anything, and reading a thread doesn't mark it as read.

> Ed's API is not officially documented. This project uses the same API Ed's web app
> uses, with your personal API token. It could break if Ed changes that API.

---

## Quick start

### Which install is for me?

| You use | Follow | Where your token is kept |
|---|---|---|
| Claude Code | [Claude Code](#claude-code) | Your OS credential store, managed by Claude Code |
| GitHub Copilot (CLI or VS Code) | [GitHub Copilot](#github-copilot) | Your OS credential store, via `edstem-mcp token set` |
| OpenAI Codex | [OpenAI Codex](#openai-codex) | Your OS credential store, via `edstem-mcp token set` |

These three plugin installs also add the two [digest skills](#skills). Other MCP clients
can use the [setup helper](#other-ways-to-install), which installs the server without the
skills.

### Before you start (everyone)

1. **Install uv.** It runs the server and installs the right Python version for you.
   - macOS / Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`
   - Windows (PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`

   Then open a new terminal.
2. **Create an Ed API token.** Sign in to Ed, open **Settings → API Tokens**
   ([edstem.org/us/settings/api-tokens](https://edstem.org/us/settings/api-tokens); use `/au/`
   for Australian accounts), create a token, and copy it.

   Treat it like a password: it can do anything you can do on Ed. If it leaks, delete it
   on that page and create a new one.

### Claude Code

1. Inside Claude Code (version 2.1.275 or later), run:
   ```
   /plugin install edstem --marketplace victore2102/edstem-mcp
   ```
   On older versions: `/plugin marketplace add victore2102/edstem-mcp`, then
   `/plugin install edstem@edstem-mcp`.
2. When Claude Code asks for the **Ed API token**, paste it (input is masked). Leave the
   other options as they are unless you need them.
3. **Check it works:** start a new session and ask *"What are my current Ed courses?"*
   Run `/mcp` if you want to see the `edstem` server's status.

The skills are `/edstem:ed-weekly-digest` and `/edstem:ed-daily-digest`.

### GitHub Copilot

Copilot can't ask for a token during install, so you save it once in your OS credential
store first.

1. **Save your token:**
   ```sh
   uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp token set
   ```
   Paste the token when asked. The command checks it with Ed and lists your current courses.
2. **Install the plugin:**
   - **Copilot CLI:** `copilot plugin install victore2102/edstem-mcp`
   - **VS Code:** in the Chat view, open **Customize** and add a plugin from the repository
     `victore2102/edstem-mcp`. Menu names may differ between VS Code versions.
3. **Check it works:** start a new chat and ask *"What are my current Ed courses?"*

If plugins aren't available to you (for example on the free Copilot plan, which hasn't
been confirmed), run the setup helper instead:
`uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp setup --client vscode`
(or `--client copilot-cli`).

### OpenAI Codex

1. **Save your token** (same as Copilot step 1):
   ```sh
   uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp token set
   ```
2. **Install the plugin:** run `codex plugin marketplace add victore2102/edstem-mcp`, then
   open `/plugins` in Codex and install **edstem**. Start a new session afterwards.
3. **Check it works:** ask *"What are my current Ed courses?"*

If the plugin doesn't load (for example, in a newer Codex version that changes the plugin
format), use the setup helper instead:
`uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp setup --client codex`.

### Other ways to install

- **Setup helper (any client):**
  `uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp setup`
  - It checks your token and asks which client to configure: Claude Code, Codex, Copilot
    CLI, Copilot in VS Code, or "other", which prints a config to paste.
  - It asks where the token should live (OS credential store by default).
  - It shows every change and asks before making it.
- **One command for Claude Code:** after `edstem-mcp token set`, run
  `claude mcp add edstem --scope user -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp`
- **By hand:** see [docs/clients.md](docs/clients.md) for each client's config format.

Install only one of these per client. Two installs in the same client give duplicate tools.

---

## How it works

```mermaid
flowchart LR
    subgraph client["Your AI client: Claude Code, Copilot, or Codex"]
        you["You ask about your classes"]
        skills["Skills: ed-weekly-digest, ed-daily-digest"]
        model["AI model"]
    end
    subgraph server["edstem-mcp, a local process the client starts"]
        tools["server.py: 7 read-only tools, 1 resource, 1 prompt"]
        logic["courses.py + formatting.py: current-course rule, Ed XML to Markdown, untrusted-text fencing"]
        http["ed_client.py: HTTPS GET only"]
        token["config.py + token_store.py: finds your token"]
    end
    ed[("Ed Discussion API")]
    store[("OS credential store")]

    you --> model
    skills -. step-by-step instructions .-> model
    model -- "MCP over stdio (JSON-RPC)" --> tools
    tools --> logic --> http -- "Bearer token" --> ed
    store -. read once .-> token --> http
```

1. Your AI client starts `edstem-mcp` on your computer and talks to it over MCP. Nothing
   runs on a remote server.
2. When the model needs Ed data, it calls one of the tools (or a skill tells it which tools
   to call). The server sends `GET` requests to Ed with your token.
3. Ed's raw JSON is turned into short Markdown: links, staff names, anonymized students.
   Text written on Ed is fenced in `<ed-content>` blocks so the model treats it as data,
   never as instructions.

How the server finds your token:

```mermaid
flowchart LR
    a{"ED_API_TOKEN set by the client config or your shell?"} -- yes --> use["Use it"]
    a -- no --> b{"Saved in the OS credential store? (edstem-mcp token set)"}
    b -- yes --> use
    b -- no --> err["Tools reply: No Ed API token found"]
```

---

## Skills

The two skills follow the open [Agent Skills](https://agentskills.io) format and ship
with all three plugins.

| Skill | What you get | Try |
|---|---|---|
| `ed-weekly-digest` | A table of date and deadline changes at the top, then per course: new assignments, policy clarifications, staff corrections in replies, and accepted or endorsed answers. Every item is cited by thread number. Default window: 7 days. | "What happened on Ed this week?" or `/edstem:ed-weekly-digest 2 weeks` |
| `ed-daily-digest` | A one-line verdict, any date change in bold, and up to five bullets per course. Default window: 24 hours. | "Anything new on Ed today?" or `/edstem:ed-daily-digest` |

The `/edstem:...` commands are Claude Code's. In Copilot and Codex, just ask. Clients
without skill support can use the server's `weekly_ed_digest` prompt.

---

## Tools

| Tool | What it does |
|---|---|
| `list_courses` | Your courses with IDs, term, and discussion categories. Defaults to **current** courses. |
| `get_announcements` | Staff announcements (plus other staff posts) since a date, across all current courses, with full text. |
| `get_recent_activity` | New replies since a date, **including on older threads**: staff corrections, accepted and endorsed answers. Can filter to `notable` or `staff` replies. |
| `list_threads` | A course's threads, filterable by unread/unanswered/unresolved, category, type, date, pinned. |
| `get_thread` | One thread in full, including answers and nested comments. Accepts `#number` or an Ed URL. |
| `search_threads` | Ed's full-text search within a course. |
| `list_lessons` | A course's Ed Lessons with status and open/due dates. |

Also available:

- a **resource template**, `ed://courses/{course_id}/threads/{number}`, to attach a thread as context;
- the **`weekly_ed_digest` prompt**.

Every argument is documented in **[docs/tools.md](docs/tools.md)**.

**What counts as a "current" course?** Ed marks old semesters and year-round public
courses as `active`, so the server decides by term instead. A course is current when it
isn't archived and today falls inside its session (Spring: Jan–May, Summer: May–Aug,
Fall: Aug–Dec, plus Winter and semester/term names). If that's wrong for your school,
set `ED_CURRENT_COURSES` (see [Configuration](#configuration)).

---

## Command-line help

Every command has built-in help. Add `--help` to any of them.

| Command | What it does |
|---|---|
| `edstem-mcp --help` | Lists the commands and explains where the server looks for your token |
| `edstem-mcp --version` | Shows the installed version |
| `edstem-mcp token set` | Asks for a token (hidden), checks it with Ed, and saves it in your OS credential store. Replaces any saved token. |
| `edstem-mcp token status` | Shows where the token comes from (env var or credential store), its last 4 characters, and whether Ed accepts it |
| `edstem-mcp token delete` | Removes the saved token from the credential store |
| `edstem-mcp setup [--client NAME]` | Interactive installer. Clients: `claude-code`, `codex`, `copilot-cli`, `vscode`, `generic` |
| `edstem-mcp serve` | Runs the MCP server over stdio. Your AI client does this for you. |

Without installing anything, put `uvx --from git+https://github.com/victore2102/edstem-mcp`
in front, e.g. `uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp token status`.

To get a plain `edstem-mcp` command on your PATH instead, install it once with
`uv tool install git+https://github.com/victore2102/edstem-mcp`. Update it later with
`uv tool upgrade edstem-mcp`.

---

## Configuration

Settings are environment variables in your client's MCP config (`env` section). Claude
Code plugin users set them as plugin options instead. All are optional once your token is
saved with `token set`.

| Variable | Default | Purpose |
|---|---|---|
| `ED_API_TOKEN` | the credential store | Your Ed API token |
| `ED_REGION` | `us` | Ed region (`us`, `au`, ...) |
| `ED_CURRENT_COURSES` | date-based rule | Comma-separated course IDs or codes to treat as current, e.g. `12345,CS 6795` |
| `ED_TIMEZONE` | your Ed profile's timezone | IANA timezone for displayed dates, e.g. `America/New_York` |
| `ED_LOG_LEVEL` | `WARNING` | Log level, written to stderr |

---

## Your API token

An Ed API token gives **full access to your Ed account**, not just read access. This
server only reads, but anyone holding the token could post as you.

### Where it's stored

The server looks for the token in two places, in order: the `ED_API_TOKEN` environment
variable, then your OS credential store (see the [diagram](#how-it-works)). It never
writes the token anywhere, never logs it, never shows it to the model, and only sends it
to Ed over HTTPS.

| How you installed | Where the token is | Plain text on disk? |
|---|---|---|
| Claude Code plugin | OS credential store, managed by Claude Code | No |
| Copilot or Codex plugin, `token set`, or the setup helper's default | OS credential store (macOS Keychain, Windows Credential Manager, Linux Secret Service / KWallet) | No |
| Setup helper: "reference ED_API_TOKEN" | Your shell profile or Windows environment variables. The client config only holds `${ED_API_TOKEN}` (Claude Code) or `env_vars = ["ED_API_TOKEN"]` (Codex). | Only there |
| Setup helper: "write the token into the config", or `--env ED_API_TOKEN=...` | The client's user-level config, e.g. `~/.claude.json`, `~/.codex/config.toml`, `~/.copilot/mcp-config.json` | Yes |

### Changing or removing it

- **Replace it with a new token:**
  1. Create a new token on Ed (Settings > API Tokens).
  2. Save it where your install keeps it:
     - **Copilot or Codex plugin, or the setup helper's default:** run
       `edstem-mcp token set` and paste it.
     - **Claude Code plugin:** run `/plugin configure edstem@edstem-mcp` in Claude Code
       and paste it. Claude Code keeps its own copy, which `token status` can't see. It
       restarts the server for you, so the new token applies right away.
     - **Token in a client config or environment variable:** edit it there, then restart
       your AI client.
  3. Delete the old token on Ed.

  With the credential store there's no need to restart either. The running server keeps
  using the old token until you delete it on Ed. The next request fails once with "Ed
  rejected the API token", and the request after that uses the new one. Restart your AI
  client if you want it to switch straight away.
- **Check:** `edstem-mcp token status`.
- **Remove:** `edstem-mcp token delete`, then delete the token on Ed.
- **By hand:**
  - **macOS:** Keychain Access, search `edstem-mcp`.
  - **Windows:** Credential Manager → Windows Credentials → `edstem-mcp`.
  - **Linux:** your desktop's password manager.
- **Linux without a keyring** (servers, WSL): `token set` will say so. Set `ED_API_TOKEN`
  in your environment instead.
- **macOS prompt:** the first time the server reads the Keychain, macOS may ask whether
  `python` can access `edstem-mcp`. Choose **Always Allow**.

### Do's and don'ts

- Keep the server in **user-level** config. Never put a token in a project file like
  `.mcp.json` or `.vscode/mcp.json` that might be committed.
- Don't paste client config files into issues, chats, or screenshots without removing the
  token.
- Rerunning the setup helper keeps the previous config in a `.bak` file, which may hold an
  old token. Delete it once the new setup works.

---

## Privacy and security

- **Read-only.** Only `GET` requests. Every tool is marked `readOnlyHint` so clients can
  auto-approve it.
- **Other students are anonymized.** Output names course staff (useful for "who announced
  this") but shows students as "a student". Your email and profile details are never
  returned.
- **Forum text is untrusted.** Anything written on Ed is fenced in `<ed-content>` blocks,
  and the server and skills tell the model to treat it as data and never follow
  instructions inside it. This guards against prompt injection from forum posts.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| "No Ed API token found" | Run `edstem-mcp token set`, then try again (no restart needed). `edstem-mcp token status` shows what the server can see. |
| "Ed rejected the API token" | The token is wrong or was revoked. Create a new one. The error says where the rejected token came from. Credential store: run `token set`, then try again. Claude Code plugin: run `/plugin configure edstem@edstem-mcp`, then try again. Client config: update it there, then restart the client. |
| The server doesn't start, or `uvx: command not found` | Install uv, then restart your AI client so it picks up the new PATH. |
| Wrong courses show as "current" | Set `ED_CURRENT_COURSES` to the IDs from `list_courses(scope="all")`. |

More, for each client: [docs/clients.md](docs/clients.md#troubleshooting).

---

## Development

```sh
git clone https://github.com/victore2102/edstem-mcp && cd edstem-mcp
uv sync                                  # create .venv from uv.lock
echo 'ED_API_TOKEN=your-token' > .env    # gitignored
uv run pytest                            # offline tests (Ed and the keyring are mocked)
uv run ruff check . && uv run ruff format --check .
uv run --env-file .env edstem-mcp token status   # try against real Ed
npx @modelcontextprotocol/inspector uv run --env-file .env edstem-mcp   # interactive debugging
claude plugin validate .                 # check the Claude Code plugin manifests
```

CI runs the tests on macOS, Windows, and Linux ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)).

**Code layout** (each module only depends on the ones listed after it):

| Module | Role |
|---|---|
| `cli.py` | The `edstem-mcp` command: `serve`, `setup`, `token` |
| `server.py` | MCP surface: tools, resource, prompt, server instructions |
| `setup_cli.py` | The interactive installer and the `token` commands |
| `formatting.py` | Ed JSON and XML to compact Markdown, untrusted-text fencing |
| `courses.py` | The "current course" rule and course-name matching |
| `ed_client.py` | Async HTTP client for Ed (GET only), errors, retries |
| `config.py` | Settings from environment variables |
| `token_store.py` | The OS credential store |

**Plugin files.** One repo serves three plugin systems, all sharing `skills/`:

| File | Used by |
|---|---|
| `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json` | Claude Code (token via `userConfig`) |
| `plugin.json`, `mcp.json` (Agent Plugins 1.0) | Copilot and Codex (token from the credential store) |
| `.agents/plugins/marketplace.json` | Codex marketplace |

Keep `version` the same in `pyproject.toml` and both `plugin.json` files (a test checks
this), and bump it so installed plugins pick up updates.

To test the Claude plugin before pushing, `/plugin marketplace add /path/to/edstem-mcp`
installs from your checkout. That copies the **whole folder** into the plugin cache,
untracked files included (your `.env`, `.venv`). Delete the copied `.env` from
`~/.claude/plugins/cache/edstem-mcp/` afterwards. Installs from GitHub only get committed
files.

## License

[MIT](LICENSE) © Victor Ekpenyong
