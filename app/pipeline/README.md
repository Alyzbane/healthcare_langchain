# Patient pipeline

[runner.py](runner.py) prepares one patient per process and caches the full
analytics only when a report or `GET /summary` requests them.

1. [Preparation](preparation.py) reads a [single-patient bundle](../../README.md) and extracts records linked to the patient.
2. [Statistics](statistics.py) groups numeric measurements by label and unit. Trends compare the earliest and latest dated values. Dates without a time zone use UTC.
3. [Reporting](report.py) formats the CLI report. The CLI prints Markdown and saves the full result to `pipeline_output.json`. Use `--json-output` to change the path.

[Targeted MCP tools](../chat/README.md) reuse these calculations on matching
readings. The 50-reading display limit applies only to `fhir_observations`.

The pipeline skips nested observation components and performs no unit conversion
or full FHIR validation. Completeness measures field presence only.
