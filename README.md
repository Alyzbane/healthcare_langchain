# Synthetic FHIR R4 pipeline

Explore one synthetic patient's records through a local API, nine read-only MCP
tools, or a Markdown and JSON report. The pipeline calculates statistics and
trends on demand. Optional OpenRouter chat answers questions using the selected
tool's results.

## Expected dataset

Use one **FHIR R4 Bundle JSON file** per patient, such as a Synthea patient export.

- `entry[].resource` must contain exactly one `Patient` with an `id`.
- Supported records are `Observation`, `Condition`, `MedicationRequest` and `Encounter`.
- Each record's `subject.reference` must match `Patient/<id>`, `urn:uuid:<id>` or the patient entry's `fullUrl`.

Use synthetic data only. Reports can include identifiers, and live chat sends
questions and selected records to external model providers.

[Run the app](app/README.md) · [Connect an MCP client](app/chat/README.md) · [Pipeline](app/pipeline/README.md)
