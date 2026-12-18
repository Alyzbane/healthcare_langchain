from typing import Any

from mcp.server.fastmcp import FastMCP


def create_mcp(result):
    server = FastMCP("synthetic-fhir")

    @server.tool()
    def fhir_summary() -> dict[str, Any]:
        """Return historical conditions, medications, counts and numeric trends."""
        return result["summary"]

    @server.tool()
    def fhir_observations(name: str) -> dict[str, Any]:
        """Find up to 50 numeric readings by name substring, in bundle order."""
        query = name.strip().casefold()
        if not query:
            raise ValueError("Provide an observation name.")
        matches = [row for row in result["structured_data"]["observations"]
                   if row["numeric_value"] is not None and query in row["code"].casefold()]
        return {"total": len(matches), "readings": matches[:50]}

    return server
