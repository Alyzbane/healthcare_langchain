"""Coordinate the offline stages and optional agent analysis."""
import asyncio
from functools import cached_property

from .preparation import extract_fhir_bundle
from .statistics import build_statistics
from .report import render_markdown


def summarize(history, statistics):
    """Stage 3. Keep direct identifiers and individual records out of model input."""
    completeness = statistics["data_completeness"]
    return {
        "record_counts": statistics["record_counts"],
        "completeness_percent": completeness["completeness_percent"],
        **history,
        "statistics": statistics["descriptive_statistics"],
        "trends": statistics["observation_trends"],
    }


class Patient:
    """One prepared bundle, with analytics cached only when requested."""

    def __init__(self, bundle):
        self.data, self.raw, _ = extract_fhir_bundle(bundle)

    @cached_property
    def history(self):
        return {
            "conditions": sorted({r["code"] for r in self.data["conditions"] if r["code"]}),
            "medications": sorted({r["medication"] for r in self.data["medications"] if r["medication"]}),
        }

    @cached_property
    def statistics(self):
        return build_statistics(self.raw["patient"], self.raw["resources"], self.data["observations"])

    @cached_property
    def summary(self):
        return summarize(self.history, self.statistics)


def run_pipeline(bundle, use_llm=False):
    patient = Patient(bundle)
    result = {"structured_data": patient.data, "statistics": patient.statistics,
              "summary": patient.summary, "insights": None}
    if use_llm:
        from app.chat.agent import answer
        messages = [{"role": "user", "content": "Summarize trends and limitations."}]
        result["insights"] = asyncio.run(answer(patient, messages)).text
    result["chat_markdown"] = render_markdown(patient.data, patient.statistics, result["insights"])
    return result
