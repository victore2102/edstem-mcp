"""`edstem-mcp setup`: an interactive, cross-platform helper for installing the server.

It (1) gets the user's Ed API token without echoing it, (2) checks the token
against Ed, (3) shows the user's current courses as proof it works, and (4) adds
the server to their AI client: by running the client's own `mcp add` command
(Claude Code, Codex, Copilot CLI), by merging Copilot's JSON config (VS Code), or
by printing a config block (any other MCP client).

Where the token ends up is the user's choice (`_choose_token_storage`):
- the OS credential store (default): no token in any config file;
- a reference to ED_API_TOKEN in the environment (Claude Code, Codex);
- the value itself, in the client's user-level MCP config.
It asks before changing anything.

Also home to `edstem-mcp token set|status|delete` (`run_token`).
"""

import getpass
import json
import os
import shutil
import subprocess
import tomllib
from datetime import date
from pathlib import Path
from typing import Literal

import anyio

from edstem_mcp.config import (
    PACKAGE_SOURCE,
    TOKEN_SETTINGS_URL,
    ConfigError,
    Settings,
    is_placeholder,
    load_settings,
)
from edstem_mcp.courses import filter_courses, parse_courses
from edstem_mcp.ed_client import EdAPIError, EdClient
from edstem_mcp.token_store import TokenStoreError, backend_name, delete_token, get_token, set_token

SERVER_NAME = "edstem"

CLIENTS = {
    "claude-code": "Claude Code",
    "codex": "OpenAI Codex (CLI, app, IDE extension)",
    "copilot-cli": "GitHub Copilot CLI",
    "vscode": "GitHub Copilot in VS Code",
    "generic": "Other MCP client (print JSON config)",
}

# Where each client's `mcp add` command keeps its user-level config (shown after install).
CLI_CONFIG_FILES = {
    "claude-code": "~/.claude.json",
    "codex": "~/.codex/config.toml",
    "copilot-cli": "~/.copilot/mcp-config.json",
}

# How each client's config refers to an environment variable instead of holding its value.
# Codex has no inline syntax; it forwards variables listed in `env_vars` (see _install_codex_toml).
# Copilot's docs don't document any variable expansion, so it always gets the value.
TOKEN_REFERENCES = {
    "claude-code": "${ED_API_TOKEN}",
    "codex": None,
}

Storage = Literal["credential-store", "reference", "value"]


def run_setup(client: str | None = None) -> int:
    _say("edstem-mcp setup\n")
    region = _region()
    token, from_env = _get_token(region)
    if _check_token(token, region) is None:
        return 1

    client = client or _choose_client()
    source = os.environ.get("EDSTEM_MCP_SOURCE", PACKAGE_SOURCE)
    launch = ["uvx", "--from", source, "edstem-mcp"]
    storage = _choose_token_storage(client, from_env)
    if storage == "credential-store":
        try:
            set_token(token)
            _say(f"Saved the token in your system's credential store ({backend_name()}).\n")
        except TokenStoreError as exc:
            _say(f"{exc}\nWriting the token into the client config instead.\n")
            storage = "value"
    server_env: dict[str, str] = {}
    if storage != "credential-store":
        server_env["ED_API_TOKEN"] = TOKEN_REFERENCES[client] if storage == "reference" else token
    if region != "us":
        server_env["ED_REGION"] = region

    if shutil.which("uvx") is None:
        _say(
            "Note: `uvx` was not found on PATH. Your AI client launches the server with it, so "
            "install uv first: https://docs.astral.sh/uv/getting-started/installation/\n"
        )

    if client == "codex" and storage == "reference":
        return _install_codex_toml(launch, region)
    if client in ("claude-code", "codex", "copilot-cli"):
        return _install_with_cli(client, launch, server_env)
    if client == "vscode":
        return _install_copilot_json(launch, server_env)
    _print_generic(launch, server_env)
    return 0


async def _fetch_user(settings: Settings) -> dict:
    async with EdClient(settings) as ed:
        return await ed.get_user()


def _check_token(token: str, region: str) -> dict | None:
    """Validate a token against Ed and show the user's current courses. None on failure."""
    try:
        settings = load_settings({"ED_API_TOKEN": token, "ED_REGION": region}, token_lookup=lambda: None)
    except ConfigError as exc:
        _say(f"Error: {exc}")
        return None
    _say("Checking the token with Ed...")
    try:
        user = anyio.run(_fetch_user, settings)
    except EdAPIError as exc:
        _say(f"Error: {exc}")
        return None
    courses = parse_courses(user)
    current = filter_courses(courses, "current", date.today(), settings.current_courses)
    _say(f"Token works. {len(courses)} enrolled courses, {len(current)} current:")
    for c in current:
        _say(f"  - {c.label} ({c.session} {c.year})")
    _say("")
    return user


def _get_token(region: str) -> tuple[str, bool]:
    """Return (token, came_from_environment)."""
    existing = os.environ.get("ED_API_TOKEN", "").strip()
    use_existing = existing and not is_placeholder(existing)
    if use_existing and _confirm("Use the ED_API_TOKEN already set in this shell?", default=True):
        return existing, True
    return _prompt_token(region), False


def _prompt_token(region: str) -> str:
    _say(
        "Create a personal API token on Ed:\n"
        f"  {TOKEN_SETTINGS_URL.format(region=region)}\n"
        "Then paste it below (input is hidden)."
    )
    while True:
        token = getpass.getpass("Ed API token: ").strip()
        if token:
            return token
        _say("No token entered.")


def _choose_token_storage(client: str, from_env: bool) -> Storage:
    """Ask where the token should live. The credential store is the default."""
    options: list[tuple[Storage, str]] = [
        (
            "credential-store",
            f"Your system's credential store ({backend_name()}). Recommended: no token in any "
            "config file; change it later with `edstem-mcp token set`.",
        )
    ]
    if from_env and client in TOKEN_REFERENCES:
        options.append(
            (
                "reference",
                "Point the config at the ED_API_TOKEN variable in your environment. Works only "
                "if the client is started where ED_API_TOKEN is set.",
            )
        )
    options.append(("value", f"Write the token into {CLIENTS[client]}'s config file (plain text)."))
    _say("Where should your token be kept?")
    for i, (_, text) in enumerate(options, 1):
        _say(f"  {i}. {text}")
    while True:
        choice = input(f"Choose 1-{len(options)} [1]: ").strip() or "1"
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            _say("")
            return options[int(choice) - 1][0]


def _choose_client() -> str:
    keys = list(CLIENTS)
    _say("Which AI client should use this server?")
    for i, key in enumerate(keys, 1):
        _say(f"  {i}. {CLIENTS[key]}")
    while True:
        choice = input(f"Choose 1-{len(keys)}: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(keys):
            return keys[int(choice) - 1]


# Each client's `mcp add` command up to (not including) the --env flags.
# The server name goes right after `add`: Claude Code's `--env` is variadic
# (`-e KEY=V KEY2=V2 ...`), so a name placed after it would be read as another env value.
CLI_ADD_COMMANDS = {
    "claude-code": ["claude", "mcp", "add", SERVER_NAME, "--scope", "user", "--transport", "stdio"],
    "codex": ["codex", "mcp", "add", SERVER_NAME],
    "copilot-cli": ["copilot", "mcp", "add", SERVER_NAME],
}


def _cli_command(client: str, launch: list[str], server_env: dict[str, str]) -> list[str]:
    env_flags = [part for k, v in server_env.items() for part in ("--env", f"{k}={v}")]
    return [*CLI_ADD_COMMANDS[client], *env_flags, "--", *launch]


def _install_with_cli(client: str, launch: list[str], server_env: dict[str, str]) -> int:
    cmd = _cli_command(client, launch, server_env)
    shown = " ".join(_mask(part) for part in cmd)
    _say(f"Command for {CLIENTS[client]}:\n  {shown}\n")
    exe = shutil.which(cmd[0])
    if exe is None:
        _say(f"`{cmd[0]}` was not found on PATH. Run the command above yourself once it's installed.")
        return 0
    if not _confirm("Run it now?", default=True):
        if _storage(server_env) != "value":
            _say("Not run. You can copy and run the command above as is.")
        else:
            _say("Not run. You can copy the command above (replace the masked token).")
        return 0
    result = subprocess.run([exe, *cmd[1:]], check=False)
    if result.returncode != 0:
        _say(f"`{cmd[0]}` exited with code {result.returncode}.")
        return result.returncode
    _finish(CLIENTS[client], CLI_CONFIG_FILES[client], _storage(server_env))
    return 0


def _install_codex_toml(launch: list[str], region: str) -> int:
    """Add a server that forwards ED_API_TOKEN by name via `env_vars`.

    `codex mcp add` can only set literal values, so append a table to config.toml.
    Python has no stdlib TOML writer, but appending a new table is safe in TOML; we
    parse the file first and refuse if it's invalid or already has this server.
    """
    path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
    block = _codex_toml_block(launch, region)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        data = tomllib.loads(existing)
    except tomllib.TOMLDecodeError:
        _say(f"{path} is not valid TOML; not touching it. Add this by hand:\n\n{block}")
        return 1
    if SERVER_NAME in (data.get("mcp_servers") or {}):
        _say(
            f"{path} already has [mcp_servers.{SERVER_NAME}]. Remove it first "
            f"(`codex mcp remove {SERVER_NAME}`) and rerun setup, or replace it by hand with:\n\n{block}"
        )
        return 1
    _say(f"This adds to {path}:\n\n{block}")
    if not _confirm("Write it now? (an existing file is backed up to .bak first)", default=True):
        return 0
    if path.exists():
        _write_private(path.with_name(path.name + ".bak"), existing)
    separator = "" if not existing.strip() else ("\n" if existing.endswith("\n") else "\n\n")
    _write_private(path, existing + separator + block)
    _say(f"Wrote {path}.")
    _finish(CLIENTS["codex"], str(path), "reference")
    return 0


def _codex_toml_block(launch: list[str], region: str) -> str:
    # A JSON string literal is also a valid TOML basic string, so json.dumps quotes safely.
    lines = [
        f"[mcp_servers.{SERVER_NAME}]",
        f"command = {json.dumps(launch[0])}",
        "args = [" + ", ".join(json.dumps(a) for a in launch[1:]) + "]",
        'env_vars = ["ED_API_TOKEN"]',
    ]
    if region != "us":
        lines += ["", f"[mcp_servers.{SERVER_NAME}.env]", f"ED_REGION = {json.dumps(region)}"]
    return "\n".join(lines) + "\n"


def _install_copilot_json(launch: list[str], server_env: dict[str, str]) -> int:
    """VS Code's Copilot reads user MCP servers from ~/.copilot/mcp-config.json,
    the same file Copilot CLI uses. It has no `mcp add` command, so we merge JSON."""
    home = Path(os.environ.get("COPILOT_HOME") or Path.home() / ".copilot")
    entry = {"type": "stdio", "command": launch[0], "args": launch[1:], "env": server_env, "tools": ["*"]}
    return _merge_json_config(home / "mcp-config.json", entry, CLIENTS["vscode"])


def _merge_json_config(path: Path, entry: dict, client_name: str) -> int:
    """Show the entry, then (if confirmed) add it at data["mcpServers"][SERVER_NAME].

    Existing content is preserved, and a .bak copy is written before any change.
    """
    _say(f"This adds an '{SERVER_NAME}' entry to {path}:")
    _say(json.dumps({"mcpServers": {SERVER_NAME: _masked_entry(entry)}}, indent=2) + "\n")
    if not _confirm("Write it now? (an existing file is backed up to .bak first)", default=True):
        return 0
    data: dict = {}
    if path.exists():
        original = path.read_text(encoding="utf-8")
        try:
            data = json.loads(original or "{}")
        except json.JSONDecodeError:
            _say(f"{path} is not valid JSON; not touching it. Add the entry above by hand.")
            return 1
        if not isinstance(data, dict):
            _say(f"{path} does not contain a JSON object; not touching it.")
            return 1
        _write_private(path.with_name(path.name + ".bak"), original)
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        _say(f"`mcpServers` in {path} is not an object; not touching it. Add the entry by hand.")
        return 1
    servers[SERVER_NAME] = entry
    _write_private(path, json.dumps(data, indent=2) + "\n")
    _say(f"Wrote {path}.")
    _finish(client_name, str(path), _storage(entry["env"]))
    return 0


def _write_private(path: Path, text: str) -> None:
    """Write a config file (which may hold the token) readable only by the owner.

    On macOS/Linux that's mode 0600. Windows has no chmod equivalent here; files under
    the user's profile folder are already private to that user by default.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if os.name != "nt":
        path.chmod(0o600)


def _print_generic(launch: list[str], server_env: dict[str, str]) -> None:
    entry = {"command": launch[0], "args": launch[1:], "env": server_env}
    _say("Add this to your client's MCP config (most use an `mcpServers` object):\n")
    _say(json.dumps({"mcpServers": {SERVER_NAME: _masked_entry(entry)}}, indent=2))
    if _storage(server_env) == "value":
        _say(
            "\nReplace the masked token with your real one. Keep it in user-level config, "
            "never in a project file that gets committed."
        )


def _masked_entry(entry: dict) -> dict:
    return {**entry, "env": {k: _mask_value(k, v) for k, v in entry["env"].items()}}


def _mask(part: str) -> str:
    """Make a command-line argument safe to display (and, for references, safe to copy)."""
    if part.startswith("ED_API_TOKEN="):
        value = part.split("=", 1)[1]
        if is_placeholder(value):
            # Single quotes stop bash, zsh and PowerShell from expanding ${...} if the
            # user copies the command; the client must receive the literal text.
            return f"'{part}'"
        return "ED_API_TOKEN=" + _mask_value("ED_API_TOKEN", value)
    return part


def _mask_value(key: str, value: str) -> str:
    if key != "ED_API_TOKEN" or is_placeholder(value):
        return value
    return "****" + value[-4:] if len(value) > 8 else "****"


def _storage(env: dict[str, str]) -> Storage:
    token = env.get("ED_API_TOKEN")
    if token is None:
        return "credential-store"
    return "reference" if is_placeholder(token) else "value"


def _finish(client_name: str, config_file: str, storage: Storage) -> None:
    if storage == "credential-store":
        where = (
            f"{config_file} contains no token; the server reads it from your system's credential\n"
            "store. Change or remove it any time with `edstem-mcp token set` / `token delete`."
        )
    elif storage == "reference":
        where = (
            f"{config_file} points at ED_API_TOKEN; the token value is not in it. Keep the\n"
            f"variable set, and start {client_name} from an environment where it is set."
        )
    else:
        where = f"Your token is stored in plain text in {config_file}."
    _say(
        f"\n{where}\n"
        f'Done. Restart {client_name}, then try asking: "What are my current Ed courses?"\n'
        "If the token ever leaks, revoke it in Ed under Settings > API Tokens and rerun setup."
    )


def run_token(action: Literal["set", "status", "delete"]) -> int:
    """`edstem-mcp token set|status|delete`: manage the token in the OS credential store."""
    region = _region()
    try:
        if action == "set":
            return _token_set(region)
        if action == "status":
            return _token_status(region)
        return _token_delete(region)
    except TokenStoreError as exc:
        _say(f"Error: {exc}")
        return 1


def _token_set(region: str) -> int:
    token = _prompt_token(region)
    if _check_token(token, region) is None:
        return 1
    set_token(token)
    _say(
        f"Saved in your system's credential store ({backend_name()}).\n"
        "A running server switches to it on its next tool call once Ed rejects the old token;\n"
        "otherwise restart your AI client.\n"
        "If this replaced an old token, delete the old one on Ed: "
        f"{TOKEN_SETTINGS_URL.format(region=region)}"
    )
    if _env_token():
        _say("\nNote: ED_API_TOKEN is set in this shell. Wherever it is set, it wins over the stored token.")
    return 0


def _token_status(region: str) -> int:
    env_token, stored = _env_token(), get_token()
    _say(f"ED_API_TOKEN environment variable: {_shown(env_token, 'not set')}")
    _say(f"Credential store ({backend_name()}): {_shown(stored, 'no token saved')}")
    _say(
        "(A Claude Code plugin install keeps its own copy in Claude Code's plugin settings; "
        "it isn't shown here.)\n"
    )
    active = env_token or stored
    if not active:
        _say("No token found. Run `edstem-mcp token set`.")
        return 1
    _say(f"In use here: the {'environment variable' if env_token else 'credential store'} token.")
    if env_token and stored:
        _say("Both are set; the environment variable wins wherever it is set.")
    return 0 if _check_token(active, region) is not None else 1


def _token_delete(region: str) -> int:
    if delete_token():
        _say(f"Deleted the token from your system's credential store ({backend_name()}).")
    else:
        _say("No token was saved in your system's credential store.")
    _say(f"To revoke the token itself, delete it on Ed: {TOKEN_SETTINGS_URL.format(region=region)}")
    return 0


def _shown(token: str | None, missing: str) -> str:
    return _mask_value("ED_API_TOKEN", token) if token else missing


def _region() -> str:
    return (os.environ.get("ED_REGION") or "us").strip().lower()


def _env_token() -> str:
    token = os.environ.get("ED_API_TOKEN", "").strip()
    return "" if is_placeholder(token) else token


def _confirm(question: str, default: bool) -> bool:
    suffix = " [Y/n] " if default else " [y/N] "
    answer = input(question + suffix).strip().lower()
    if not answer:
        return default
    return answer in ("y", "yes")


def _say(text: str) -> None:
    print(text, flush=True)
