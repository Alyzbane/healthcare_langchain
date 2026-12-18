"""Coordinate the offline stages and optional agent analysis."""
import asyncio

from .preparation import extract_fhir_bundle
from .statistics import build_statistics
from .report import render_markdown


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
        from app.chat.agent import answer
        messages = [{"role": "user", "content": "Summarize trends and limitations."}]
        result["insights"] = asyncio.run(answer(result, messages, live)).text
    result["chat_markdown"] = render_markdown(data, stats, result["insights"])
    return result
