"""Runtime configuration, read from environment variables.

The server's only contract with whoever launches it (Claude Code, Codex, opencode,
Copilot, or `uv run --env-file .env` in development) is the process environment.
This module never reads or writes config files itself. That keeps behavior
independent of the directory the client launches the server from.

Environment variables:
    ED_API_TOKEN      Required. Personal API token from Ed's settings page.
    ED_REGION         Optional. "us" (default), "au", or another Ed region prefix.
    ED_API_BASE_URL   Optional. Full API base URL; overrides ED_REGION (used in tests).
    ED_CURRENT_COURSES Optional. Comma-separated course IDs or codes that should
                      count as "current", overriding the date-based rule.
    ED_TIMEZONE       Optional. IANA timezone for displaying dates (e.g.
                      "America/New_York"). Defaults to the timezone in the
                      user's Ed profile.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TOKEN_SETTINGS_URL = "https://edstem.org/{region}/settings/api-tokens"


class ConfigError(Exception):
    """Configuration is missing or invalid. The message tells the user how to fix it."""


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)  # never include the token in reprs or logs
    region: str = "us"
    api_base_url: str = "https://us.edstem.org/api"
    current_courses: tuple[str, ...] = ()
    timezone: ZoneInfo | None = None

    @property
    def web_base_url(self) -> str:
        """Base URL for links a human can open in the browser."""
        return f"https://edstem.org/{self.region}"


def _is_placeholder(value: str) -> bool:
    """True for a variable reference a client passed through without substituting it."""
    return value.startswith(("$", "{env:", "%"))


def _optional(env: dict[str, str], key: str) -> str:
    """Read an optional variable; an unsubstituted placeholder counts as unset.

    Example: a Claude Code plugin option the user left empty could arrive as the
    literal text "${user_config.ed_timezone}".
    """
    value = env.get(key, "").strip()
    return "" if _is_placeholder(value) else value


def load_settings(env: dict[str, str] | None = None) -> Settings:
    """Build Settings from the environment, failing with an actionable message."""
    env = dict(os.environ) if env is None else env

    region = _optional(env, "ED_REGION").lower() or "us"

    token = env.get("ED_API_TOKEN", "").strip()
    if not token:
        raise ConfigError(
            "ED_API_TOKEN is not set. Create a personal API token at "
            f"{TOKEN_SETTINGS_URL.format(region=region)}, then add it to the `env` "
            "section of this MCP server's config in your AI client (or run "
            "`edstem-mcp setup`). If your config references an environment variable "
            "(env_vars, ${ED_API_TOKEN}, {env:ED_API_TOKEN}), set ED_API_TOKEN in the "
            "environment your AI client is started from, then restart the client."
        )
    if _is_placeholder(token):
        # A client that doesn't expand variables passes the reference through as text.
        raise ConfigError(
            f"ED_API_TOKEN arrived as the literal text {token!r}, so your AI client did not "
            "substitute the variable. Either ED_API_TOKEN is not set in the environment the "
            "client was started from, or this client doesn't support variable references. "
            "Set the variable and restart the client, or put the token value in the config."
        )

    api_base_url = _optional(env, "ED_API_BASE_URL").rstrip("/") or f"https://{region}.edstem.org/api"

    current_courses = tuple(
        part.strip() for part in _optional(env, "ED_CURRENT_COURSES").split(",") if part.strip()
    )

    timezone = None
    tz_name = _optional(env, "ED_TIMEZONE")
    if tz_name:
        try:
            timezone = ZoneInfo(tz_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ConfigError(
                f"ED_TIMEZONE={tz_name!r} is not a valid IANA timezone (example: America/Chicago)."
            ) from exc

    return Settings(
        token=token,
        region=region,
        api_base_url=api_base_url,
        current_courses=current_courses,
        timezone=timezone,
    )
