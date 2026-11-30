"""edstem-mcp: a read-only MCP server for Ed Discussion."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("edstem-mcp")
except PackageNotFoundError:  # running from a source checkout without install
    __version__ = "0.0.0"
