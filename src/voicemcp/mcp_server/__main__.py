"""MCP entrypoint over stdio. Logging goes to stderr - stdout carries the
protocol, anything written there corrupts the session."""

import logging
import sys
from pathlib import Path

from voicemcp.adapters.api_client import VoicemcpApiClient
from voicemcp.config import Settings
from voicemcp.logging import JsonFormatter
from voicemcp.mcp_server.server import build_mcp
from voicemcp.mcp_server.tools import build_tools


def main() -> None:
    settings = Settings()
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level.upper())

    state_path = settings.mcp_state_path or (Path.home() / ".voicemcp" / "state.json")
    api = VoicemcpApiClient(settings.mcp_api_url)
    tools = build_tools(api, state_path, poll_timeout_s=settings.mcp_poll_timeout_s)
    build_mcp(tools).run()


if __name__ == "__main__":
    main()
