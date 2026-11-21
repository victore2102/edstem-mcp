"""Checks that the Claude Code plugin manifests stay consistent with the package."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
MARKETPLACE = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text())
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())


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
