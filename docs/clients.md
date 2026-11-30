# Installing in each AI client

The recommended installs are the plugins in the README's
[Quick start](../README.md#quick-start). This page covers everything else: configuring
the MCP server by hand, or with the setup helper, which does it for you:

```sh
uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp setup
```

Every client launches the same command:

```
uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

Only the config format differs between clients. Before you start,
[install uv and create an Ed API token](../README.md#before-you-start-everyone).

## Where should the token live?

You have three options. The README's [token section](../README.md#your-api-token)
covers the trade-offs.

1. **In your OS credential store (recommended).** Run
   `uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp token set` once.
   Then leave `ED_API_TOKEN` out of the client config entirely. The server finds the token
   in the macOS Keychain, Windows Credential Manager, or Linux Secret Service. No config
   file ever holds it.
2. **In your environment, with the config referring to it.** Set `ED_API_TOKEN` in your
   shell profile (or Windows environment variables), and let the client config reference
   it. Each section below shows that client's syntax. Claude Code and Codex document this.
   Copilot doesn't.
3. **In the client's user-level config.** Paste the token into the `env` section. Use user
   scope, not a project file that might get committed.

With option 1, every example below works with the `env` / `--env` part removed.

The server never writes files. It reads `ED_API_TOKEN` from its environment, and falls
back to the credential store. If a client passes a reference through without
substituting it and nothing is saved in the credential store, every tool reports that the
token "arrived as the literal text" `${ED_API_TOKEN}`, so you'll know.

---

## Claude Code

**Plugin (token kept in your OS's secure credential store):**

```
/plugin install edstem --marketplace victore2102/edstem-mcp
```

On Claude Code versions before 2.1.275, run `/plugin marketplace add victore2102/edstem-mcp`
first, then `/plugin install edstem@edstem-mcp`. Claude Code asks for the token when the
plugin is enabled. The plugin runs the server from its own copy of this repo with
`uv run --directory ${CLAUDE_PLUGIN_ROOT} --no-dev --frozen edstem-mcp`.

**CLI, token in the credential store** (user scope, so it works in every project):

```sh
claude mcp add edstem --scope user --transport stdio \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

**CLI, token in the config** (plain text in `~/.claude.json`):

```sh
claude mcp add edstem --scope user --transport stdio --env ED_API_TOKEN=YOUR_TOKEN \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

Put the name (`edstem`) **before** `--env`. `--env` accepts several values, so a name
placed after it is read as another variable. Everything after `--` is the server command.

**Referencing an environment variable instead:** Claude Code expands `${VAR}` in MCP
config at every scope, including user-scoped servers in `~/.claude.json`:

```sh
claude mcp add edstem --scope user --transport stdio --env 'ED_API_TOKEN=${ED_API_TOKEN}' \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

The single quotes stop your shell from substituting the variable itself, so the config
stores the reference, not the value. The equivalent JSON entry is:

```json
{
  "mcpServers": {
    "edstem": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/victore2102/edstem-mcp", "edstem-mcp"],
      "env": { "ED_API_TOKEN": "${ED_API_TOKEN}" }
    }
  }
}
```

Check it with `claude mcp list`, or `/mcp` inside a session.
Docs: <https://code.claude.com/docs/en/mcp>

---

## OpenAI Codex (CLI, app, and IDE extension share one config)

**Plugin (includes the digest skills):**

```sh
codex plugin marketplace add victore2102/edstem-mcp
```

Then open `/plugins` in Codex, install **edstem**, and save your token with
`edstem-mcp token set` (option 1 above). The marketplace file is
`.agents/plugins/marketplace.json`, and the plugin uses the root `plugin.json` and
`mcp.json`. If the plugin doesn't load, use one of the configurations below.

**CLI, token in the credential store (no token in config):**

```sh
codex mcp add edstem -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

**CLI (stores the token value):**

```sh
codex mcp add edstem --env ED_API_TOKEN=YOUR_TOKEN \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

**Or edit `~/.codex/config.toml` (keeps the token out of the file).** The `env_vars`
option forwards the variable by name from the environment Codex runs in. `codex mcp add`
has no flag for this, so the setup helper appends this table for you when you choose to
reference the variable:

```toml
[mcp_servers.edstem]
command = "uvx"
args = ["--from", "git+https://github.com/victore2102/edstem-mcp", "edstem-mcp"]
env_vars = ["ED_API_TOKEN"]
```

To hardcode the token instead, replace `env_vars` with:

```toml
[mcp_servers.edstem.env]
ED_API_TOKEN = "YOUR_TOKEN"
```

Docs: <https://developers.openai.com/codex/mcp>

---

## GitHub Copilot CLI

**Plugin (includes the digest skills):**

```sh
copilot plugin install victore2102/edstem-mcp
```

Copilot installs straight from the repo, using the root `plugin.json`, `mcp.json`, and
`skills/` (the Agent Plugins format). It can't ask for a token during install, so save it
once with `edstem-mcp token set` (option 1 above). `copilot plugin list` shows installed
plugins.

**CLI, plain MCP server** (drop `--env ...` if the token is in the credential store):

```sh
copilot mcp add edstem --env ED_API_TOKEN=YOUR_TOKEN \
  -- uvx --from git+https://github.com/victore2102/edstem-mcp edstem-mcp
```

Or run `/mcp add` inside Copilot CLI and fill in the form. Server type: STDIO.

**Or edit `~/.copilot/mcp-config.json`** (or `$COPILOT_HOME/mcp-config.json`):

```json
{
  "mcpServers": {
    "edstem": {
      "type": "local",
      "command": "uvx",
      "args": ["--from", "git+https://github.com/victore2102/edstem-mcp", "edstem-mcp"],
      "env": { "ED_API_TOKEN": "YOUR_TOKEN" },
      "tools": ["*"]
    }
  }
}
```

Copilot's docs don't say whether `${VAR}` references are expanded in this file, so the
setup helper always stores the value for Copilot. You can try
`"ED_API_TOKEN": "${ED_API_TOKEN}"`. If tools report the token "arrived as the literal
text", Copilot didn't expand it.

Docs: <https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers>

---

## GitHub Copilot in VS Code

Current VS Code reads user-level MCP servers from the same file as Copilot CLI,
`~/.copilot/mcp-config.json`, in the `mcpServers` format shown above. Using
`"type": "stdio"` also works there. The setup helper's **VS Code** option writes this
entry for you, making a `.bak` backup first.

From inside VS Code you can also run **MCP: Add Server** from the Command Palette.

**Older `.vscode/mcp.json` format** (deprecated by VS Code, but supports a secure
password prompt so the token never sits in a file):

```json
{
  "inputs": [
    { "type": "promptString", "id": "ed-api-token", "description": "Ed API token", "password": true }
  ],
  "servers": {
    "edstem": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "git+https://github.com/victore2102/edstem-mcp", "edstem-mcp"],
      "env": { "ED_API_TOKEN": "${input:ed-api-token}" }
    }
  }
}
```

Docs: <https://code.visualstudio.com/docs/copilot/customization/mcp-servers>

---

## Any other MCP client

The server works with any MCP client that can launch a local (stdio) server. Most accept
this shape somewhere in their settings. Leave out `env` if your token is in the
credential store.

```json
{
  "mcpServers": {
    "edstem": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/victore2102/edstem-mcp", "edstem-mcp"],
      "env": { "ED_API_TOKEN": "YOUR_TOKEN" }
    }
  }
}
```

`edstem-mcp setup --client generic` prints this for you.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| Tool error "No Ed API token found" | Neither the client config nor the credential store has a token. Run `edstem-mcp token set` and try again (no restart needed), or check the `env` section. If you reference a shell variable, restart the client from a shell where it's exported. `edstem-mcp token status` shows what the server can see. |
| macOS asks whether `python` may access the keychain item `edstem-mcp` | Expected the first time; choose **Always Allow**. |
| `token set` says no credential store is available (Linux servers, WSL) | Use the `ED_API_TOKEN` environment variable instead. |
| "Ed rejected the API token" | The token is wrong or was revoked. Create a new one. If the error says it came from the credential store, run `edstem-mcp token set` and try again. For the Claude Code plugin, run `/plugin configure edstem@edstem-mcp` and try again. Otherwise update it where your client config sets it, then restart the client. |
| Token "arrived as the literal text `${ED_API_TOKEN}`" | The client didn't substitute the variable. Either it isn't set where the client was started (on macOS, start the client from a terminal), or the client doesn't support references. Store the value instead. |
| Server won't start / `uvx: command not found` | Install uv, then restart the client so it picks up the new PATH. |
| Wrong courses show as "current" | Set `ED_CURRENT_COURSES` to the course IDs from `list_courses(scope="all")`. |
| Dates in the wrong timezone | Set `ED_TIMEZONE`, e.g. `America/Los_Angeles`. |
| Want to see what's happening | Set `ED_LOG_LEVEL=DEBUG`. Logs go to stderr, which most clients show in their MCP logs. |

To update to the latest version, run
`uvx --refresh --from git+https://github.com/victore2102/edstem-mcp edstem-mcp --version`
and restart your client. To pin a version, add `@<tag-or-commit>` to the end of the git URL.
