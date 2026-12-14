"""MCP server wiring: three tools over stdio.

Tool descriptions are what the model reads - keep them precise about
preconditions and outputs. Entry: python -m voicemcp.mcp_server
"""

from mcp.server.mcpserver import MCPServer

from voicemcp.mcp_server.tools import McpTools


def build_mcp(tools: McpTools) -> MCPServer:
    server = MCPServer(
        name="voicemcp",
        instructions=(
            "Voice cloning tools. Typical flow: set_audio_sample(path) once, "
            "then clone(text) to generate speech in that voice, then "
            "play('last'). The API must be running (default "
            "http://127.0.0.1:8000)."
        ),
    )
    server.add_tool(
        tools.set_audio_sample,
        name="set_audio_sample",
        description=(
            "Register a voice sample from an audio or video file on this "
            "machine. Takes the first 20 seconds, validates there is "
            "exactly one speaker, and makes it the active profile. Call "
            "this before clone()."
        ),
    )
    server.add_tool(
        tools.clone,
        name="clone",
        description=(
            "Generate speech from text in the active voice profile. Blocks "
            "until the audio is ready and returns the local file path; on "
            "timeout returns the job id to check later."
        ),
    )
    server.add_tool(
        tools.play,
        name="play",
        description=(
            "Play audio through this machine's speakers. Pass 'last' (the "
            "most recent clone result) or an explicit file path."
        ),
    )
    return server
