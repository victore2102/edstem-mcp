import json
import os
import stat

import pytest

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
        ("claude-code", True, "y", True),
        ("claude-code", True, "n", False),
        ("opencode", True, "", True),  # default is yes
        ("codex", False, "y", False),  # token was typed in, nothing to reference
        ("copilot-cli", True, "y", False),  # no documented variable expansion
        ("vscode", True, "y", False),
    ],
)
def test_choose_reference(monkeypatch, client, from_env, answer, expected):
    monkeypatch.setattr("builtins.input", lambda _prompt="": answer)
    assert setup_cli._choose_reference(client, from_env) is expected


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
