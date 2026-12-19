import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from langchain_mcp_adapters.tools import load_mcp_tools
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_connected_server_and_client_session

from app.api import create_app
from app.chat.agent import lookup_schema, run_lookup
from app.chat.fhir_tools import create_mcp
from app.pipeline.runner import Patient, run_pipeline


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
    def test_offline_stages(self):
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
                summary = await client.call_tool("fhir_summary", {})
                counts = await client.call_tool("fhir_counts", {})
                self.assertEqual(counts.structuredContent, summary.structuredContent["record_counts"])
                for key in ("conditions", "medications", "encounters"):
                    response = await client.call_tool(f"fhir_{key}", {})
                    self.assertEqual(response.structuredContent, {key: []})

    async def test_compact_lookup(self):
        async with create_connected_server_and_client_session(create_mcp(Patient(BUNDLE))) as client:
            tools = {t.name: t for t in await load_mcp_tools(client)}
            operations = lookup_schema(tools)["parameters"]["properties"]["operation"]["enum"]
            self.assertEqual(len(operations), 9)
            for operation in operations:
                args = {"name": "weight"} if "name" in tools[operation].args else {}
                call = {"type": "tool_call", "id": "1", "name": "fhir_lookup",
                        "args": {"operation": operation, **args}}
                routed = await run_lookup(tools, call)
                direct = await client.call_tool(operation, args)
                self.assertEqual(routed.name, operation)
                self.assertEqual(routed.artifact["structured_content"], direct.structuredContent)

    async def test_targeted_measurements(self):
        # The newest reading is beyond the display limit and precedes an undated one.
        extra = [reading("2025-01-01", 61) for _ in range(50)]
        extra += [reading("2025-03-01", 65), reading(None, 57)]
        patient = Patient({**BUNDLE, "entry": BUNDLE["entry"] + extra})
        async with create_connected_server_and_client_session(create_mcp(patient)) as client:
            async def query(tool, name="weight"):
                result = await client.call_tool(tool, {"name": name})
                return result.structuredContent

            rows = await query("fhir_observations")
            self.assertEqual((rows["total"], len(rows["readings"])), (54, 50))
            self.assertEqual((await query("fhir_latest"))["reading"]["value"], 65)
            self.assertIsNone((await query("fhir_latest", "unknown"))["reading"])
            stats = (await query("fhir_statistics"))["statistics"][0]
            self.assertEqual((stats["sample_count"], stats["mean"]), (54, 61))
            self.assertEqual((await query("fhir_trends"))["trends"][0]["absolute_change"], 5)
        self.assertNotIn("statistics", vars(patient))

    def test_http_limits(self):
        patient = Patient(BUNDLE)
        with TestClient(create_app(patient)) as client:
            self.assertEqual(client.get("/counts").json()["Observation"], 2)
            self.assertNotIn("statistics", vars(patient))
            self.assertEqual(client.get("/summary").json()["statistics"][0]["mean"], 61)
            self.assertIn("statistics", vars(patient))
            body = {"messages": [{"role": "user", "content": "x" * 2049}]}
            self.assertEqual(client.post("/v1/chat/completions", json=body).status_code, 413)

    @unittest.skipUnless(os.getenv("RUN_LIVE_TEST") == "1", "Opt-in OpenRouter integration")
    def test_live_chat(self):
        question = "Give both recorded weights in kg as digits in one sentence."
        with TestClient(create_app(Patient(BUNDLE))) as client:
            response = client.post("/v1/chat/completions", json={
                "messages": [{"role": "user", "content": question}]})
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        print(json.dumps(result))
        self.assertEqual(result["fhir_tool"], "fhir_observations")
        text = result["choices"][0]["message"]["content"]
        self.assertIn("60", text)
        self.assertIn("62", text)
        self.assertGreater(result["usage"]["prompt_tokens"], 0)
        self.assertLessEqual(result["usage"]["completion_tokens"], 1024)
