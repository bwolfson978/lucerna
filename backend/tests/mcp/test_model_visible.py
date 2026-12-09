"""What a model reads about the MCP server's tools, pinned exactly: the tool list. Claude,
ChatGPT and the website assistant all read these same bytes.

The text of each tool's result is fixed by the models it is written from
(``app/tools/outputs.py``: field order is key order) and its numbers by the engine
tests; ``tests/agent/test_turn_pinned.py`` still pins two website turns with the result
text the model reads in them.

A failure here means every model is about to be told something different. If that is the
point of your change, run ``python -m pytest tests/mcp/test_model_visible.py
--snapshot-update`` and review the diff. If you were only restructuring code, the diff
should be empty.
"""

from mcp.shared.memory import create_connected_server_and_client_session

from app.mcp.server import mcp


async def test_tool_list(pinned):
    """Names, titles, descriptions, input schemas, annotations and ``_meta``, as listed."""
    async with create_connected_server_and_client_session(mcp) as session:
        listed = await session.list_tools()
    tools = [
        tool.model_dump(mode="json", by_alias=True, exclude_none=True) for tool in listed.tools
    ]
    assert tools == pinned
