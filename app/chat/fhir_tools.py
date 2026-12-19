"""Read-only MCP tools for one prepared synthetic patient."""
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.pipeline.runner import Patient
from app.pipeline.statistics import calculate_descriptive_statistics, calculate_observation_trends, parse_date


def reading(row):
    return {"name": row["code"], "value": row["numeric_value"],
            "unit": row["unit"], "date": row["effective_date"]}


def create_mcp(patient: Patient):
    server = FastMCP("synthetic-fhir")
    data = patient.data

    def observations(name):
        query = name.strip().casefold()
        if not query:
            raise ValueError("Provide an observation name.")
        return [r for r in data["observations"]
                if r["numeric_value"] is not None and query in r["code"].casefold()]

    @server.tool()
    def fhir_counts() -> dict[str, int]:
        """Record totals by resource type."""
        return data["record_counts"]

    @server.tool()
    def fhir_summary() -> dict[str, Any]:
        """Patient overview with counts and historical conditions and medications."""
        return {"record_counts": fhir_counts(), **patient.history}

    @server.tool()
    def fhir_conditions() -> dict[str, Any]:
        """Conditions with status and onset."""
        return {"conditions": data["conditions"]}

    @server.tool()
    def fhir_medications() -> dict[str, Any]:
        """Medication requests with dates and status."""
        return {"medications": data["medications"]}

    @server.tool()
    def fhir_encounters() -> dict[str, Any]:
        """Visit types, dates and status."""
        return {"encounters": data["encounters"]}

    @server.tool()
    def fhir_observations(name: str) -> dict[str, Any]:
        """Numeric readings by name substring (first 50)."""
        rows = observations(name)
        return {"total": len(rows), "readings": [reading(r) for r in rows[:50]]}

    @server.tool()
    def fhir_latest(name: str) -> dict[str, Any]:
        """Latest dated numeric reading by name."""
        latest = latest_date = None
        for row in observations(name):
            date = parse_date(row["effective_date"])
            if date and (latest_date is None or date > latest_date):
                latest, latest_date = row, date
        return {"reading": reading(latest) if latest else None}

    @server.tool()
    def fhir_statistics(name: str) -> dict[str, Any]:
        """Mean, median, range and standard deviation by measurement and unit."""
        return {"statistics": calculate_descriptive_statistics(observations(name))}

    @server.tool()
    def fhir_trends(name: str | None = None) -> dict[str, Any]:
        """First-to-last changes. Omit name for all measurements."""
        rows = observations(name) if name is not None else data["observations"]
        return {"trends": calculate_observation_trends(rows)}

    return server
