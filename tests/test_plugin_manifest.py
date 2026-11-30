"""Checks that the plugin manifests (Claude Code, Agent Plugins for Copilot/Codex) and
skills stay consistent with the package and with each other."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
MARKETPLACE = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())
AGENT_PLUGIN = json.loads((ROOT / "plugin.json").read_text())
AGENT_MCP = json.loads((ROOT / "mcp.json").read_text())
CODEX_MARKETPLACE = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text())
SKILLS = sorted((ROOT / "skills").glob("*/SKILL.md"))


def test_marketplace_lists_this_repo_as_the_plugin():
    (entry,) = MARKETPLACE["plugins"]
    assert entry["name"] == PLUGIN["name"]  # names must match or install fails
    assert entry["source"] == "./"


def test_plugin_version_matches_package():
    assert PLUGIN["version"] == PYPROJECT["project"]["version"]


def test_token_is_a_sensitive_option():
    token = PLUGIN["userConfig"]["ed_api_token"]
    assert token["sensitive"] is True
    assert token["required"] is True


def test_server_env_only_uses_declared_options():
    env = PLUGIN["mcpServers"]["edstem"]["env"]
    assert env["ED_API_TOKEN"] == "${user_config.ed_api_token}"
    used = {m for value in env.values() for m in re.findall(r"\$\{user_config\.(\w+)\}", value)}
    assert used <= set(PLUGIN["userConfig"])


def test_server_runs_the_package_entry_point():
    args = PLUGIN["mcpServers"]["edstem"]["args"]
    assert args[-1] in PYPROJECT["project"]["scripts"]
    assert "${CLAUDE_PLUGIN_ROOT}" in args
    assert "--no-dev" in args


def test_all_manifests_agree_on_name_version_license():
    assert AGENT_PLUGIN["name"] == PLUGIN["name"] == CODEX_MARKETPLACE["plugins"][0]["name"]
    assert AGENT_PLUGIN["version"] == PLUGIN["version"] == PYPROJECT["project"]["version"]
    assert AGENT_PLUGIN["license"] == PLUGIN["license"] == PYPROJECT["project"]["license"] == "MIT"
    assert (ROOT / "LICENSE").is_file()


def test_agent_plugin_manifest_uses_spec_fields_only():
    assert AGENT_PLUGIN["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert re.fullmatch(r"[a-z0-9]([a-z0-9.-]{0,62}[a-z0-9])?", AGENT_PLUGIN["name"])
    # Component paths are fixed by the spec (skills/, mcp.json) and not allowed in the manifest.
    assert not {"skills", "mcpServers", "hooks"} & set(AGENT_PLUGIN)


def test_agent_mcp_runs_the_package_without_a_token():
    assert AGENT_MCP["$schema"] == "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
    server = AGENT_MCP["mcpServers"]["edstem"]
    assert server["type"] == "stdio"
    assert server["command"] == "uv"
    assert "${PLUGIN_ROOT}" in server["args"] and server["args"][-1] in PYPROJECT["project"]["scripts"]
    assert "env" not in server  # the token comes from the OS credential store


def test_codex_marketplace_entry_has_required_fields():
    (entry,) = CODEX_MARKETPLACE["plugins"]
    assert {"name", "source", "policy", "category"} <= set(entry)
    assert {"installation", "authentication"} <= set(entry["policy"])


def test_skills_follow_agent_skills_spec():
    assert [p.parent.name for p in SKILLS] == ["ed-daily-digest", "ed-weekly-digest"]
    for path in SKILLS:
        text = path.read_text()
        front = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        assert front, path
        fields = dict(line.split(": ", 1) for line in front.group(1).splitlines())
        assert set(fields) == {"name", "description"}  # portable fields only
        assert fields["name"] == path.parent.name
        assert 1 <= len(fields["description"]) <= 1024
        assert "<ed-content>" in text  # every skill repeats the untrusted-content rule
