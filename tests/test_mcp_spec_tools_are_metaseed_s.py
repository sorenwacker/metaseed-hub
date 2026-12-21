"""The hub's Spec Builder MCP tools are metaseed's, not a copy (#423, metaseed ADR 011).

The hub defined its own 20 tools under the names metaseed's server uses, and
they drifted: ``spec_create`` took no display name or ontology, and
``spec_compare`` was missing. The hub registers metaseed's tools with a store
on its draft table instead, and these tests fail when it defines one again.
"""

from __future__ import annotations

import ast
from contextlib import asynccontextmanager
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from metaseed.agent.mcp.tools.spec_builder import register_spec_builder_tools

MCP_PACKAGE = Path(__file__).resolve().parent.parent / "src" / "metaseed_hub" / "mcp"


def _metaseeds_tools() -> set[str]:
    """The tools metaseed's registrar provides to a host without local files."""

    @asynccontextmanager
    async def no_store():  # never entered: registering opens no store
        yield None

    scratch = FastMCP("scratch")
    register_spec_builder_tools(scratch, no_store)
    return set(scratch._tool_manager._tools)


def _defined_tools(source: str) -> set[str]:
    """The functions a module registers with ``@mcp.tool(...)``."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            if isinstance(target, ast.Attribute) and target.attr == "tool":
                found.add(node.name)
    return found


def test_the_hub_defines_no_tool_metaseeds_registrar_provides() -> None:
    copies = {
        f"{path.name}: {name}"
        for path in sorted(MCP_PACKAGE.glob("*.py"))
        for name in _defined_tools(path.read_text()) & _metaseeds_tools()
    }

    assert not copies, f"the hub defines metaseed's Spec Builder tools itself: {sorted(copies)}"


def test_the_hub_serves_every_tool_metaseeds_registrar_provides() -> None:
    from metaseed_hub.mcp import create_mcp_server

    served = set(create_mcp_server()._tool_manager._tools)

    assert _metaseeds_tools() <= served


def test_the_hub_writes_no_file_through_the_spec_tools() -> None:
    """No ``spec_save`` and no ``output_path``: the server is not the caller's machine."""
    import inspect

    from metaseed_hub.mcp import create_mcp_server

    tools = create_mcp_server()._tool_manager._tools

    assert "spec_save" not in tools
    assert "output_path" not in inspect.signature(tools["spec_export"].fn).parameters


def test_the_scan_sees_a_tool_defined_in_a_registrar() -> None:
    source = """
def register(mcp):
    @mcp.tool()
    async def spec_add_entity(draft: str, entity: str) -> str:
        return ""
"""

    assert _defined_tools(source) == {"spec_add_entity"}
