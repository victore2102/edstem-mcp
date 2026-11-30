"""The `edstem-mcp` command: serve MCP (the default), `setup`, and `token`.

Kept apart from server.py so the MCP server never depends on the installer.
"""

import argparse
import logging
import sys

from edstem_mcp import __version__
from edstem_mcp.server import build_server, log_level
from edstem_mcp.setup_cli import CLIENTS, run_setup, run_token

README = "https://github.com/victore2102/edstem-mcp#readme"

TOKEN_HELP = f"""\
Where the server gets your Ed API token, in order:
  1. the ED_API_TOKEN environment variable (set by your AI client's config, or your shell)
  2. your OS credential store: macOS Keychain, Windows Credential Manager, or
     Secret Service / KWallet on Linux (saved with `edstem-mcp token set`)

Create or revoke tokens on Ed: Settings > API Tokens (https://edstem.org/us/settings/api-tokens).
Full guide: {README}
"""

SETUP_HELP = """\
Interactive installer. It:
  1. asks for your Ed API token (hidden) and checks it with Ed,
  2. asks which AI client to configure (or use --client),
  3. asks where the token should live:
       - your OS credential store (default; no token in any config file)
       - a reference to ED_API_TOKEN in your environment (Claude Code, Codex)
       - the token itself, in the client's config file
  4. adds this server to the client, showing every change and asking first.
"""

TOKEN_COMMANDS = """\
  set     ask for a token (hidden), check it with Ed, and save it; replaces any saved token
  status  show where the token comes from (env var or credential store) and whether Ed accepts it
  delete  remove the saved token from the credential store (revoke it on Ed separately)
"""


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        stream=sys.stderr,
        level=log_level(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.command == "setup":
        raise SystemExit(run_setup(args.client))
    if args.command == "token":
        raise SystemExit(run_token(args.action))
    build_server().run(transport="stdio")


def _parser() -> argparse.ArgumentParser:
    raw = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(
        prog="edstem-mcp",
        description=(
            "Read-only MCP server for Ed Discussion (edstem.org).\n"
            "With no command it serves MCP over stdio; your AI client runs it for you."
        ),
        epilog=TOKEN_HELP,
        formatter_class=raw,
    )
    parser.add_argument("--version", action="version", version=f"edstem-mcp {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="{serve,setup,token}")
    sub.add_parser(
        "serve",
        help="Run the MCP server over stdio (the default). AI clients start this for you.",
        description="Run the MCP server over stdio. You normally don't run this yourself.",
    )
    setup = sub.add_parser(
        "setup",
        help="Check your Ed token and add this server to your AI client.",
        description=SETUP_HELP,
        epilog=TOKEN_HELP,
        formatter_class=raw,
    )
    setup.add_argument(
        "--client",
        choices=list(CLIENTS),
        help="Which AI client to configure (asked interactively if omitted).",
    )
    token = sub.add_parser(
        "token",
        help="Save, check, or delete your Ed token in the OS credential store.",
        description=TOKEN_COMMANDS,
        epilog=TOKEN_HELP,
        formatter_class=raw,
    )
    token.add_argument("action", choices=["set", "status", "delete"])
    return parser
