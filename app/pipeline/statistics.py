"""Deterministic statistics for FHIR R4 patient bundles.

All calculations in this module are performed with Python, not an LLM.
The completeness score measures only the fields configured below. It is
not a clinical quality score and does not imply that missing data is wrong.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from statistics import mean, median, pstdev
from typing import Any


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return True


def parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def calculate_completeness(patient: dict, resources: dict) -> dict:
    """Score populated configured fields on the Patient and clinical resources."""
    patient_fields = (
        "name", "birthDate", "gender", "address",
        "telecom", "identifier", "maritalStatus",
    )
    checks = []
    for field in patient_fields:
        checks.append({
            "resource": "Patient",
            "field": field,
            "populated": _present(patient.get(field)),
        })

    resource_field_map = {
        "Condition": ("code", "clinicalStatus", "verificationStatus", "onsetDateTime"),
        "Observation": ("code", "status", "effectiveDateTime", "valueQuantity"),
        "MedicationRequest": ("medicationCodeableConcept", "status", "intent", "authoredOn"),
        "Encounter": ("status", "class", "type", "period"),
    }
    for resource_type, fields in resource_field_map.items():
        for index, item in enumerate(resources.get(resource_type, []), start=1):
            for field in fields:
                # Medication can also be represented by medicationReference.
                populated = _present(item.get(field))
                if resource_type == "MedicationRequest" and field == "medicationCodeableConcept":
                    populated = populated or _present(item.get("medicationReference"))
                checks.append({
                    "resource": f"{resource_type}[{index}]",
                    "field": field,
                    "populated": populated,
                })

    populated = sum(1 for item in checks if item["populated"])
    total = len(checks)
    return {
        "populated_fields": populated,
        "assessed_fields": total,
        "completeness_percent": round(populated / total * 100, 2) if total else 0.0,
        "missing_fields": [
            f'{item["resource"]}.{item["field"]}'
            for item in checks if not item["populated"]
        ],
        "scope_note": (
            "Score covers configured fields only. It is a data completeness "
            "indicator, not a measure of clinical correctness or quality."
        ),
    }


def calculate_descriptive_statistics(observations: list[dict]) -> list[dict]:
    """Calculate n, mean, median, min, max, and population standard deviation."""
    grouped = defaultdict(list)
    for item in observations:
        numeric = item.get("numeric_value")
        unit = item.get("unit") or "unspecified"
        code = item.get("code") or "Unknown observation"
        if isinstance(numeric, (int, float)):
            grouped[(code, unit)].append(float(numeric))

    results = []
    for (code, unit), values in sorted(grouped.items()):
        results.append({
            "observation": code,
            "unit": unit,
            "sample_count": len(values),
            "mean": round(mean(values), 3),
            "median": round(median(values), 3),
            "minimum": round(min(values), 3),
            "maximum": round(max(values), 3),
            "population_standard_deviation": round(pstdev(values), 3),
        })
    return results


def calculate_observation_trends(observations: list[dict]) -> list[dict]:
    """Compare earliest and latest dated numeric values for each code + unit."""
    grouped = defaultdict(list)
    for item in observations:
        numeric = item.get("numeric_value")
        dt = parse_date(item.get("effective_date"))
        if isinstance(numeric, (int, float)) and dt is not None:
            grouped[(item.get("code") or "Unknown observation",
                     item.get("unit") or "unspecified")].append((dt, float(numeric)))

    trends = []
    for (code, unit), points in sorted(grouped.items()):
        if len(points) < 2:
            continue
        points.sort(key=lambda pair: pair[0])
        first_date, first_value = points[0]
        last_date, last_value = points[-1]
        difference = last_value - first_value
        percent_change = (
            difference / abs(first_value) * 100 if first_value != 0 else None
        )
        trends.append({
            "observation": code,
            "unit": unit,
            "measurements": len(points),
            "first_date": first_date.isoformat(),
            "first_value": first_value,
            "latest_date": last_date.isoformat(),
            "latest_value": last_value,
            "absolute_change": round(difference, 3),
            "percent_change": round(percent_change, 2) if percent_change is not None else None,
            "interpretation_note": (
                "Descriptive comparison only. It does not establish cause, "
                "clinical significance, or a diagnosis."
            ),
        })
    return trends


def build_statistics(patient: dict, resources: dict, observations: list[dict]) -> dict:
    return {
        "data_completeness": calculate_completeness(patient, resources),
        "descriptive_statistics": calculate_descriptive_statistics(observations),
        "observation_trends": calculate_observation_trends(observations),
        "record_counts": {
            resource_type: len(items)
            for resource_type, items in resources.items()
        },
    }
