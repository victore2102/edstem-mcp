import json
import os
import stat

import pytest
from conftest import user_payload

from edstem_mcp import setup_cli

LAUNCH = ["uvx", "--from", "git+https://example.test/edstem-mcp", "edstem-mcp"]
ENV = {"ED_API_TOKEN": "secret-token-1234"}


@pytest.fixture
def answer_yes(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _prompt="": "y")


def test_claude_command_puts_name_before_variadic_env():
    cmd = setup_cli._cli_command("claude-code", LAUNCH, ENV)
    assert cmd[:4] == ["claude", "mcp", "add", "edstem"]
    assert cmd.index("--env") > cmd.index("edstem")
    sep = cmd.index("--")
    assert cmd[sep + 1 :] == LAUNCH
    assert cmd[cmd.index("--scope") + 1] == "user"


@pytest.mark.parametrize("client", ["codex", "copilot-cli"])
def test_other_cli_commands(client):
    cmd = setup_cli._cli_command(client, LAUNCH, ENV)
    assert cmd[2:4] == ["add", "edstem"]
    assert "ED_API_TOKEN=secret-token-1234" in cmd
    assert cmd[cmd.index("--") + 1 :] == LAUNCH


def test_mask_hides_token():
    assert setup_cli._mask("ED_API_TOKEN=secret-token-1234") == "ED_API_TOKEN=****1234"
    assert setup_cli._mask_value("ED_API_TOKEN", "short") == "****"
    assert setup_cli._mask("--scope") == "--scope"


def test_merge_creates_new_file(tmp_path, answer_yes, capsys):
    path = tmp_path / "sub" / "config.json"
    entry = {"command": "uvx", "env": dict(ENV)}
    assert setup_cli._merge_json_config(path, ("mcp", "servers"), entry, "env", "X", {"$schema": "s"}) == 0
    data = json.loads(path.read_text())
    assert data == {"$schema": "s", "mcp": {"servers": {"edstem": entry}}}
    assert "secret-token-1234" not in capsys.readouterr().out  # preview is masked


def test_merge_preserves_existing_and_backs_up(tmp_path, answer_yes):
    path = tmp_path / "mcp-config.json"
    original = {"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}
    path.write_text(json.dumps(original))
    entry = {"command": "uvx", "env": dict(ENV)}
    assert setup_cli._merge_json_config(path, ("mcpServers",), entry, "env", "X") == 0
    data = json.loads(path.read_text())
    assert data["mcpServers"]["other"] == {"command": "x"}
    assert data["mcpServers"]["edstem"] == entry
    assert data["theme"] == "dark"
    assert json.loads((tmp_path / "mcp-config.json.bak").read_text()) == original


def test_merge_refuses_invalid_json(tmp_path, answer_yes):
    path = tmp_path / "bad.json"
    path.write_text("{ not json")
    assert setup_cli._merge_json_config(path, ("mcpServers",), {"env": {}}, "env", "X") == 1
    assert path.read_text() == "{ not json"


def test_merge_respects_no(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")
    path = tmp_path / "c.json"
    assert setup_cli._merge_json_config(path, ("mcpServers",), {"env": {}}, "env", "X") == 0
    assert not path.exists()


# --- referencing ED_API_TOKEN instead of storing it ---------------------------------


def test_claude_reference_is_passed_literally_and_shown_quoted():
    cmd = setup_cli._cli_command("claude-code", LAUNCH, {"ED_API_TOKEN": "${ED_API_TOKEN}"})
    assert "ED_API_TOKEN=${ED_API_TOKEN}" in cmd  # Claude Code expands it at launch
    # Shown in single quotes so a copied command isn't expanded by the user's shell.
    assert setup_cli._mask("ED_API_TOKEN=${ED_API_TOKEN}") == "'ED_API_TOKEN=${ED_API_TOKEN}'"


def test_reference_values_are_not_masked():
    assert setup_cli._mask_value("ED_API_TOKEN", "{env:ED_API_TOKEN}") == "{env:ED_API_TOKEN}"


@pytest.mark.parametrize(
    ("client", "from_env", "answer", "expected"),
    [
        ("claude-code", True, "", "credential-store"),  # default
        ("claude-code", True, "2", "reference"),
        ("claude-code", True, "3", "value"),
        ("opencode", True, "2", "reference"),
        ("codex", False, "2", "value"),  # typed-in token: nothing to reference
        ("copilot-cli", True, "2", "value"),  # no documented variable expansion
        ("vscode", False, "1", "credential-store"),
    ],
)
def test_choose_token_storage(monkeypatch, client, from_env, answer, expected):
    monkeypatch.setattr("builtins.input", lambda _prompt="": answer)
    assert setup_cli._choose_token_storage(client, from_env) == expected


def test_storage_is_read_back_from_env_block():
    assert setup_cli._storage({}) == "credential-store"
    assert setup_cli._storage({"ED_API_TOKEN": "${ED_API_TOKEN}"}) == "reference"
    assert setup_cli._storage({"ED_API_TOKEN": "abc"}) == "value"


def test_credential_store_command_carries_no_token():
    cmd = setup_cli._cli_command("claude-code", LAUNCH, {})
    assert "--env" not in cmd and not any("ED_API_TOKEN" in part for part in cmd)


# --- edstem-mcp token set|status|delete ------------------------------------------


@pytest.fixture
def ed_accepts(monkeypatch):
    async def fake_fetch(settings):
        assert settings.token == "new-token-5678"
        return user_payload()

    monkeypatch.setattr(setup_cli, "_fetch_user", fake_fetch)
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda _prompt="": "new-token-5678")
    monkeypatch.delenv("ED_API_TOKEN", raising=False)


def test_token_set_validates_then_saves(ed_accepts, memory_keyring, capsys):
    memory_keyring.set_password("edstem-mcp", "api-token", "old-token")
    assert setup_cli.run_token("set") == 0
    assert memory_keyring.store[("edstem-mcp", "api-token")] == "new-token-5678"
    out = capsys.readouterr().out
    assert "Token works" in out and "delete the old one on Ed" in out
    assert "new-token-5678" not in out


def test_token_set_rejected_token_is_not_saved(monkeypatch, memory_keyring):
    async def rejected(settings):
        raise setup_cli.EdAPIError("Ed rejected the API token", 401)

    monkeypatch.setattr(setup_cli, "_fetch_user", rejected)
    monkeypatch.setattr(setup_cli.getpass, "getpass", lambda _prompt="": "bad-token")
    assert setup_cli.run_token("set") == 1
    assert memory_keyring.store == {}


def test_token_status_reports_source_and_masks(ed_accepts, memory_keyring, monkeypatch, capsys):
    assert setup_cli.run_token("status") == 1  # nothing anywhere
    memory_keyring.set_password("edstem-mcp", "api-token", "new-token-5678")
    assert setup_cli.run_token("status") == 0
    out = capsys.readouterr().out
    assert "****5678" in out and "credential store token" in out and "new-token-5678" not in out


def test_token_status_env_wins(monkeypatch, memory_keyring, capsys):
    async def ok(settings):
        assert settings.token == "env-token-0000"
        return user_payload()

    monkeypatch.setattr(setup_cli, "_fetch_user", ok)
    monkeypatch.setenv("ED_API_TOKEN", "env-token-0000")
    memory_keyring.set_password("edstem-mcp", "api-token", "stored-token-1111")
    assert setup_cli.run_token("status") == 0
    out = capsys.readouterr().out
    assert "environment variable token" in out and "Both are set" in out


def test_token_delete(memory_keyring, capsys):
    memory_keyring.set_password("edstem-mcp", "api-token", "x")
    assert setup_cli.run_token("delete") == 0
    assert memory_keyring.store == {}
    assert setup_cli.run_token("delete") == 0
    assert "No token was saved" in capsys.readouterr().out


def test_codex_block_forwards_variable_by_name():
    block = setup_cli._codex_toml_block(LAUNCH, "us")
    data = setup_cli.tomllib.loads(block)["mcp_servers"]["edstem"]
    assert data == {"command": "uvx", "args": LAUNCH[1:], "env_vars": ["ED_API_TOKEN"]}
    au = setup_cli.tomllib.loads(setup_cli._codex_toml_block(LAUNCH, "au"))
    assert au["mcp_servers"]["edstem"]["env"] == {"ED_REGION": "au"}


def test_codex_toml_appends_and_backs_up(tmp_path, monkeypatch, answer_yes):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    path = tmp_path / "config.toml"
    original = 'model = "gpt-5"\n\n[mcp_servers.other]\ncommand = "x"\n'
    path.write_text(original)
    assert setup_cli._install_codex_toml(LAUNCH, "us") == 0
    data = setup_cli.tomllib.loads(path.read_text())
    assert data["model"] == "gpt-5"
    assert data["mcp_servers"]["other"] == {"command": "x"}
    assert data["mcp_servers"]["edstem"]["env_vars"] == ["ED_API_TOKEN"]
    assert "ED_API_TOKEN =" not in path.read_text()  # no token value anywhere
    assert (tmp_path / "config.toml.bak").read_text() == original
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_codex_toml_creates_new_file(tmp_path, monkeypatch, answer_yes):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "new"))
    assert setup_cli._install_codex_toml(LAUNCH, "us") == 0
    assert "edstem" in setup_cli.tomllib.loads((tmp_path / "new" / "config.toml").read_text())["mcp_servers"]


def test_codex_toml_refuses_existing_entry_or_bad_toml(tmp_path, monkeypatch, answer_yes):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    path = tmp_path / "config.toml"
    for content in ('[mcp_servers.edstem]\ncommand = "old"\n', "not = [valid"):
        path.write_text(content)
        assert setup_cli._install_codex_toml(LAUNCH, "us") == 1
        assert path.read_text() == content


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_json_merge_writes_owner_only(tmp_path, answer_yes):
    path = tmp_path / "c.json"
    setup_cli._merge_json_config(path, ("mcpServers",), {"env": dict(ENV)}, "env", "X")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
