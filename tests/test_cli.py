import pytest

from edstem_mcp import cli


def run(capsys, *argv):
    with pytest.raises(SystemExit) as exc:
        cli.main(list(argv))
    return exc.value.code, capsys.readouterr().out


def test_version(capsys):
    code, out = run(capsys, "--version")
    assert code == 0 and out.startswith("edstem-mcp ")


@pytest.mark.parametrize("argv", [["--help"], ["setup", "--help"], ["token", "--help"]])
def test_help_explains_token_lookup(capsys, argv):
    code, out = run(capsys, *argv)
    assert code == 0
    assert "ED_API_TOKEN environment variable" in out and "edstem-mcp token set" in out


def test_top_level_help_lists_commands(capsys):
    _, out = run(capsys, "--help")
    for command in ("serve", "setup", "token"):
        assert command in out


def test_token_help_lists_actions(capsys):
    _, out = run(capsys, "token", "--help")
    for action in ("set", "status", "delete"):
        assert f"  {action}" in out


def test_dispatches_to_setup_and_token(monkeypatch):
    calls = []
    monkeypatch.setattr(cli, "run_setup", lambda client: calls.append(("setup", client)) or 0)
    monkeypatch.setattr(cli, "run_token", lambda action: calls.append(("token", action)) or 3)
    with pytest.raises(SystemExit) as exc:
        cli.main(["setup", "--client", "codex"])
    assert exc.value.code == 0
    with pytest.raises(SystemExit) as exc:
        cli.main(["token", "status"])
    assert exc.value.code == 3
    assert calls == [("setup", "codex"), ("token", "status")]


def test_unknown_client_is_rejected(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["setup", "--client", "not-a-client"])
    assert exc.value.code == 2
