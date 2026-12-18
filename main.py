"""Run the synthetic FHIR pipeline or serve one prepared bundle."""
import argparse
import asyncio
import json
import os
from pathlib import Path

from preparation import extract_fhir_bundle
from pipeline_statistics import build_statistics
from report import render_markdown


def summarize(data, statistics):
    """Stage 3. Keep direct identifiers and individual records out of model input."""
    completeness = statistics["data_completeness"]
    return {
        "record_counts": statistics["record_counts"],
        "completeness_percent": completeness["completeness_percent"],
        "conditions": sorted({r["code"] for r in data["conditions"] if r["code"]}),
        "medications": sorted({r["medication"] for r in data["medications"] if r["medication"]}),
        "statistics": statistics["descriptive_statistics"],
        "trends": statistics["observation_trends"],
    }


def run_pipeline(bundle, use_llm=False, live=False):
    data, raw, observations = extract_fhir_bundle(bundle)  # Stage 1
    stats = build_statistics(raw["patient"], raw["resources"], observations)  # Stage 2
    summary = summarize(data, stats)
    result = {"structured_data": data, "statistics": stats, "summary": summary, "insights": None}
    if use_llm:
        from agent import answer
        messages = [{"role": "user", "content": "Summarize trends and limitations."}]
        result["insights"] = asyncio.run(answer(result, messages, live)).text
    result["chat_markdown"] = render_markdown(data, stats, result["insights"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--llm", action="store_true", help="Include agent output (mock by default)")
    mode.add_argument("--skip-llm", action="store_true", help="Offline report (default)")
    mode.add_argument("--mcp", action="store_true", help="Serve MCP over stdio")
    mode.add_argument("--api", action="store_true", help="Serve local HTTP API")
    parser.add_argument("--live-openai", action="store_true", help="Use OpenAI instead of the mock")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--json-output", type=Path, default=Path("pipeline_output.json"))
    args = parser.parse_args()
    if args.live_openai and not os.getenv("OPENAI_API_KEY"):
        parser.error("--live-openai requires OPENAI_API_KEY")
    result = run_pipeline(json.loads(args.input.read_bytes()), args.llm, args.live_openai)
    if args.mcp:
        from fhir_tools import create_mcp
        create_mcp(result).run(transport="stdio")
    elif args.api:
        import uvicorn
        from interfaces import create_app
        uvicorn.run(create_app(result, args.live_openai), host="127.0.0.1", port=args.port)
    else:
        args.json_output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(result["chat_markdown"])


if __name__ == "__main__":
    main()
