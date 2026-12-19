"""Run the synthetic FHIR pipeline or serve one prepared bundle."""
import argparse
import json
from pathlib import Path

from app.pipeline.runner import Patient, run_pipeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--llm", action="store_true", help="Include live OpenRouter analysis")
    mode.add_argument("--skip-llm", action="store_true", help="Offline report (default)")
    mode.add_argument("--mcp", action="store_true", help="Serve MCP over stdio")
    mode.add_argument("--api", action="store_true", help="Serve local HTTP API")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--json-output", type=Path, default=Path("pipeline_output.json"))
    args = parser.parse_args()
    bundle = json.loads(args.input.read_bytes())
    if args.mcp:
        from app.chat.fhir_tools import create_mcp
        create_mcp(Patient(bundle)).run(transport="stdio")
    elif args.api:
        import uvicorn
        from app.api import create_app
        uvicorn.run(create_app(Patient(bundle)), host="127.0.0.1", port=args.port)
    else:
        result = run_pipeline(bundle, args.llm)
        args.json_output.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(result["chat_markdown"])


if __name__ == "__main__":
    main()
