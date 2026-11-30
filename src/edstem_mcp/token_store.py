"""The Ed API token in the operating system's credential store.

macOS Keychain, Windows Credential Manager, or Secret Service / KWallet on Linux,
via the `keyring` library. This is the fallback when ED_API_TOKEN isn't set, so
plugin installs (Copilot, Codex) need no token in any config file.

Every keyring call goes through this module so tests can swap in a fake backend.
"""

from __future__ import annotations

import logging

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

logger = logging.getLogger(__name__)

SERVICE = "edstem-mcp"
USERNAME = "api-token"


class TokenStoreError(Exception):
    """The credential store can't be used. The message says what to do instead."""


def get_token() -> str | None:
    """The stored token, or None if there is none or no credential store is available.

    Never raises: a machine without a keyring must still be able to start the server
    and fall through to the "set ED_API_TOKEN" error.
    """
    try:
        token = keyring.get_password(SERVICE, USERNAME)
    except Exception as exc:  # any backend failure means "no stored token"
        logger.debug("Credential store unavailable: %s", exc)
        return None
    return token.strip() if token and token.strip() else None


def set_token(token: str) -> None:
    try:
        keyring.set_password(SERVICE, USERNAME, token)
    except KeyringError as exc:
        raise TokenStoreError(
            f"Couldn't save to your system's credential store ({exc.__class__.__name__}). "
            "This is common on Linux servers and WSL, which have no keyring. Set the "
            "ED_API_TOKEN environment variable instead (see the README)."
        ) from exc


def delete_token() -> bool:
    """Remove the stored token. Returns False if there was none."""
    try:
        keyring.delete_password(SERVICE, USERNAME)
    except PasswordDeleteError:
        return False
    except KeyringError as exc:
        raise TokenStoreError(f"Couldn't access your system's credential store: {exc}") from exc
    return True


def backend_name() -> str:
    """A readable name for the active backend, e.g. 'macOS Keyring'."""
    backend = keyring.get_keyring()
    return getattr(backend, "name", None) or type(backend).__name__
