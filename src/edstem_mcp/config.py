"""Runtime configuration, read from environment variables.

The server's contract with whoever launches it (Claude Code, Codex, Copilot, or
`uv run --env-file .env` in development) is the process environment,
plus one fallback: when ED_API_TOKEN isn't set, the token is read from the OS
credential store (see token_store.py, `edstem-mcp token set`). This module never
reads or writes config files.

Environment variables:
    ED_API_TOKEN      Personal API token from Ed's settings page. Required unless
                      the token was saved with `edstem-mcp token set`.
    ED_REGION         Optional. "us" (default), "au", or another Ed region prefix.
    ED_API_BASE_URL   Optional. Full API base URL; overrides ED_REGION (used in tests).
    ED_CURRENT_COURSES Optional. Comma-separated course IDs or codes that should
                      count as "current", overriding the date-based rule.
    ED_TIMEZONE       Optional. IANA timezone for displaying dates (e.g.
                      "America/New_York"). Defaults to the timezone in the
                      user's Ed profile.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from edstem_mcp import token_store

TOKEN_SETTINGS_URL = "https://edstem.org/{region}/settings/api-tokens"
PACKAGE_SOURCE = "git+https://github.com/victore2102/edstem-mcp"
# The full command, since plugin installs don't put `edstem-mcp` on PATH.
TOKEN_SET_COMMAND = f"uvx --from {PACKAGE_SOURCE} edstem-mcp token set"


class ConfigError(Exception):
    """Configuration is missing or invalid. The message tells the user how to fix it."""


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)  # never include the token in reprs or logs
    region: str = "us"
    api_base_url: str = "https://us.edstem.org/api"
    current_courses: tuple[str, ...] = ()
    timezone: ZoneInfo | None = None
    token_source: Literal["env", "credential store"] = "env"

    @property
    def web_base_url(self) -> str:
        """Base URL for links a human can open in the browser."""
        return f"https://edstem.org/{self.region}"


def is_placeholder(value: str) -> bool:
    """True for a variable reference a client passed through without substituting it."""
    return value.startswith(("$", "{env:", "%"))


def _optional(env: dict[str, str], key: str) -> str:
    """Read an optional variable; an unsubstituted placeholder counts as unset.

    Example: a Claude Code plugin option the user left empty could arrive as the
    literal text "${user_config.ed_timezone}".
    """
    value = env.get(key, "").strip()
    return "" if is_placeholder(value) else value


def load_settings(
    env: dict[str, str] | None = None,
    token_lookup: Callable[[], str | None] = token_store.get_token,
) -> Settings:
    """Build Settings from the environment, failing with an actionable message.

    Token order: ED_API_TOKEN, then the OS credential store. An unexpanded
    reference like "${ED_API_TOKEN}" counts as unset, so the store is tried next.
    """
    env = dict(os.environ) if env is None else env

    region = _optional(env, "ED_REGION").lower() or "us"

    token = env.get("ED_API_TOKEN", "").strip()
    source: Literal["env", "credential store"] = "env"
    if not token or is_placeholder(token):
        stored = token_lookup()
        if stored:
            token, source = stored, "credential store"
    if not token:
        raise ConfigError(
            "No Ed API token found. Create a personal API token at "
            f"{TOKEN_SETTINGS_URL.format(region=region)}, then save it to your system's "
            f"credential store by running `{TOKEN_SET_COMMAND}` in a terminal, and try again "
            "(no restart needed). If this server's config is meant to pass ED_API_TOKEN, "
            "check that it does; if it refers to an environment variable, set that variable "
            "where your AI client starts, then restart the client."
        )
    if is_placeholder(token):
        # A client that doesn't expand variables passes the reference through as text.
        raise ConfigError(
            f"ED_API_TOKEN arrived as the literal text {token!r}, so your AI client did not "
            "substitute the variable. Either ED_API_TOKEN is not set in the environment the "
            "client was started from, or this client doesn't support variable references. "
            "Set the variable and restart the client, or save the token with "
            f"`{TOKEN_SET_COMMAND}`."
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
        token_source=source,
    )
