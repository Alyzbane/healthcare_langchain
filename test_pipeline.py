import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from interfaces import create_app
from main import ask_openai, run_pipeline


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
    @patch("main.ask_openai", side_effect=AssertionError("Unexpected network request"))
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
                args=[str(Path(__file__).with_name("main.py")), str(path), "--mcp"],
            )
            async with stdio_client(server) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = await client.list_tools()
                self.assertEqual({t.name for t in tools.tools}, {"fhir_summary", "fhir_observations"})
                summary = await client.call_tool("fhir_summary", {})
                readings = await client.call_tool("fhir_observations", {"name": "weight"})
                self.assertEqual(summary.structuredContent["statistics"][0]["mean"], 61)
                self.assertEqual(readings.structuredContent["total"], 2)

    @patch.dict("os.environ", OPENAI_API_KEY="fake")
    @patch("langchain_openai.ChatOpenAI.invoke", return_value=AIMessage(content="Mean 61 kg"))
    def test_http_chat(self, invoke):
        with TestClient(create_app(run_pipeline(BUNDLE), ask_openai)) as client:
            self.assertEqual(client.get("/summary").json()["statistics"][0]["mean"], 61)
            invoke.assert_not_called()
            body = {"messages": [{"role": "user", "content": "Mean weight?"}]}
            response = client.post("/v1/chat/completions", json=body)
            self.assertEqual(response.json()["choices"][0]["message"]["content"], "Mean 61 kg")
            messages = invoke.call_args.args[0]
            self.assertIn('"mean": 61', messages[0]["content"])
            self.assertEqual(messages[-1]["content"], "Mean weight?")
            self.assertEqual(run_pipeline(BUNDLE, use_llm=True)["insights"], "Mean 61 kg")
