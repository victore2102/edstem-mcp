"""MCP server entry point.

Phase 0 stub. In Phase 3 this becomes a FastMCP server that speaks JSON-RPC
over stdio. Because stdout is the protocol channel, this module must never
print to stdout; all diagnostics go through `logging`, which writes to stderr.
"""

import logging
import sys

logger = logging.getLogger("edstem_mcp")


def main() -> None:
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logger.info("edstem-mcp stub: no server yet (Phase 0)")


if __name__ == "__main__":
    main()
