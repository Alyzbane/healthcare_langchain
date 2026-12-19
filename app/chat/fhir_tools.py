from typing import Any, Literal

from mcp.server.fastmcp import FastMCP


def create_mcp(patient):
    server = FastMCP("synthetic-fhir")

    @server.tool()
    def fhir_summary(section: Literal["counts", "history", "statistics", "trends", "all"] = "all") -> dict[str, Any]:
        """Select one section. Use counts for record totals."""
        if section == "counts":
            return patient.data["record_counts"]
        if section == "history":
            return patient.history
        if section == "all":
            return patient.summary
        return {section: patient.summary[section]}

    @server.tool()
    def fhir_observations(name: str) -> dict[str, Any]:
        """Numeric readings by name substring (first 50)."""
        query = name.strip().casefold()
        if not query:
            raise ValueError("Provide an observation name.")
        matches = [r for r in patient.data["observations"]
                   if r["numeric_value"] is not None and query in r["code"].casefold()]
        return {"total": len(matches), "readings": [
            {"name": r["code"], "value": r["numeric_value"], "unit": r["unit"], "date": r["effective_date"]}
            for r in matches[:50]
        ]}

    return server
