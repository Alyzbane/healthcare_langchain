"""Stage 1. Extract records linked to one synthetic patient."""
from typing import Any


def code_text(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    if value.get("text"):
        return value["text"]
    for coding in value.get("coding", []):
        if coding.get("display"):
            return coding["display"]
        if coding.get("code"):
            return coding["code"]
    return None


def first_effective_date(resource: dict) -> str | None:
    for key in ("effectiveDateTime", "issued", "authoredOn", "onsetDateTime"):
        if resource.get(key):
            return resource[key]
    period = resource.get("effectivePeriod") or resource.get("period") or {}
    return period.get("start") or period.get("end")


def extract_fhir_bundle(bundle: dict) -> tuple[dict, dict, list[dict]]:
    """Extract one Patient and related clinical resources from a FHIR Bundle."""
    if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
        raise ValueError("Expected a FHIR R4 Bundle.")
    entries = bundle.get("entry")
    if not isinstance(entries, list):
        raise ValueError("Expected Bundle.entry array.")
    entries = [e for e in entries if isinstance(e, dict) and isinstance(e.get("resource"), dict)]
    patients = [e for e in entries if e["resource"].get("resourceType") == "Patient"]
    if len(patients) != 1:
        raise ValueError("Expected exactly one Patient per bundle.")
    patient = patients[0]["resource"]
    patient_id = patient.get("id")
    if not patient_id:
        raise ValueError("Patient.id is required.")
    references = {f"Patient/{patient_id}", f"urn:uuid:{patient_id}"}
    if patients[0].get("fullUrl"):
        references.add(patients[0]["fullUrl"])

    resources = {key: [] for key in ("Condition", "Observation", "MedicationRequest", "Encounter")}
    for entry in entries:
        resource = entry["resource"]
        kind = resource.get("resourceType")
        if kind in resources and (resource.get("subject") or {}).get("reference") in references:
            resources[kind].append(resource)

    observations = []
    for item in resources["Observation"]:
        numeric = None
        unit = None
        quantity = item.get("valueQuantity") or {}
        if isinstance(quantity.get("value"), (int, float)):
            numeric = float(quantity["value"])
            unit = quantity.get("unit") or quantity.get("code") or "unspecified"
        elif isinstance(item.get("valueInteger"), (int, float)):
            numeric = float(item["valueInteger"])
            unit = "unspecified"
        elif isinstance(item.get("valueDecimal"), (int, float)):
            numeric = float(item["valueDecimal"])
            unit = "unspecified"

        observations.append({
            "code": code_text(item.get("code")) or "Unknown observation",
            "status": item.get("status"),
            "effective_date": first_effective_date(item),
            "value": quantity.get("value") if quantity else (
                item.get("valueInteger", item.get("valueDecimal"))
            ),
            "numeric_value": numeric,
            "unit": unit,
            "interpretation": code_text((item.get("interpretation") or [None])[0]),
        })

    structured = {
        "patient": {
            "id": patient_id,
            "name": patient.get("name"),
            "birth_date": patient.get("birthDate"),
            "gender": patient.get("gender"),
            "address": patient.get("address"),
            "telecom": patient.get("telecom"),
        },
        "conditions": [
            {
                "code": code_text(r.get("code")),
                "clinical_status": code_text(r.get("clinicalStatus")),
                "verification_status": code_text(r.get("verificationStatus")),
                "onset_date": r.get("onsetDateTime"),
            } for r in resources["Condition"]
        ],
        "observations": observations,
        "medications": [
            {
                "medication": code_text(r.get("medicationCodeableConcept"))
                    or (r.get("medicationReference") or {}).get("display"),
                "status": r.get("status"),
                "intent": r.get("intent"),
                "authored_on": r.get("authoredOn"),
            } for r in resources["MedicationRequest"]
        ],
        "encounters": [
            {
                "status": r.get("status"),
                "type": code_text((r.get("type") or [{}])[0]) if r.get("type") else None,
                "start": (r.get("period") or {}).get("start"),
                "end": (r.get("period") or {}).get("end"),
            } for r in resources["Encounter"]
        ],
        "record_counts": {key: len(value) for key, value in resources.items()},
    }
    return structured, {"patient": patient, "resources": resources}, observations
