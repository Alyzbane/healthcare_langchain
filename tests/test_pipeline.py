import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.api import create_app
from app.pipeline.runner import run_pipeline


def reading(date, value, subject="Patient/p1"):
    return {"resource": {"resourceType": "Observation", "subject": {"reference": subject},
                         "code": {"text": "Weight"}, "effectiveDateTime": date,
                         "valueQuantity": {"value": value, "unit": "kg"}}}


BUNDLE = {"resourceType": "Bundle", "entry": [
    {"resource": {"resourceType": "Patient", "id": "p1"}},
    reading("2025-02-01T10:00:00Z", 62, "urn:uuid:p1"),
    reading("2025-01-01", 60), reading("2025-01-02", 99, "Patient/p2"),
    reading("2025-01-03", 100, ""),
]}


class PipelineTest(unittest.IsolatedAsyncioTestCase):
    @patch("app.chat.agent.ChatOpenAI", side_effect=AssertionError("Unexpected network request"))
    def test_offline_stages(self, _):
        result = run_pipeline(BUNDLE)
        summary = result["summary"]
        self.assertEqual(summary["record_counts"]["Observation"], 2)
        self.assertEqual(summary["statistics"][0]["mean"], 61)
        self.assertEqual(summary["trends"][0]["absolute_change"], 2)
        self.assertIn("60.0 to 62.0", result["chat_markdown"])
        self.assertIsNone(result["insights"])
        with self.assertRaises(ValueError):
            run_pipeline({"resourceType": "Bundle", "entry": BUNDLE["entry"] * 2})

    async def test_mcp_stdio(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bundle.json"
            path.write_text(json.dumps(BUNDLE))
            server = StdioServerParameters(
                command=sys.executable,
                args=[str(Path(__file__).resolve().parents[1] / "main.py"), str(path), "--mcp"],
            )
            async with stdio_client(server) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = await client.list_tools()
                self.assertEqual({t.name for t in tools.tools}, {"fhir_summary", "fhir_observations"})
                summary = await client.call_tool("fhir_summary", {})
                readings = await client.call_tool("fhir_observations", {"name": "weight"})
                self.assertEqual(summary.structuredContent["statistics"][0]["mean"], 61)
                self.assertEqual(readings.structuredContent["total"], 2)

    @patch("app.chat.agent.ChatOpenAI", side_effect=AssertionError("Unexpected OpenAI client"))
    def test_http_chat(self, _):
        with TestClient(create_app(run_pipeline(BUNDLE))) as client:
            self.assertEqual(client.get("/summary").json()["statistics"][0]["mean"], 61)
            for question, tool, evidence in [
                ("What changed?", "fhir_summary", "61.0"),
                ("Show readings for weight", "fhir_observations", "62.0"),
            ]:
                body = {"messages": [{"role": "user", "content": question}]}
                response = client.post("/v1/chat/completions", json=body)
                text = response.json()["choices"][0]["message"]["content"]
                self.assertIn(tool, text)
                self.assertIn(evidence, text)
