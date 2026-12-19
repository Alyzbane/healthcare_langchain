# Synthetic FHIR R4 MVP

Python 3.12 with FastAPI, Uvicorn, the official MCP Python SDK and LangChain OpenRouter. One local synthetic patient per process.
The HTTP server has no authentication. Keep it on loopback and use synthetic data only.
The local report includes patient identifiers. Model input includes clinical labels,
dates, statistics and chat history. It is not anonymized.

## Project layout

- `main.py` handles command-line options and starts the selected service.
- `app/pipeline/` contains preparation, statistics, reporting and the pipeline runner.
- `app/chat/` contains the LangChain agent and shared FHIR MCP tools.
- `app/api.py` defines the FastAPI routes and request models.
- `tests/` covers the pipeline, MCP and HTTP chat.

## Run in PowerShell

```powershell
uv venv .venv --python 3.12
uv pip install -r requirements.txt
$python = (Resolve-Path .venv\Scripts\python.exe).Path
$bundle = (Get-ChildItem .\synthea_sample_data_fhir_latest\Abby*.json | Select-Object -First 1).FullName
& $python -m unittest -v
& $python main.py $bundle
```

The default command prints Markdown and writes pipeline_output.json.
Use --json-output to change the destination.

1. **Prepare** in `app/pipeline/preparation.py`. Require one Patient with an ID. Match subject references by Patient/id, urn:uuid:id or the patient's fullUrl.
2. **Calculate** in `app/pipeline/statistics.py`. Count records, assess configured fields and group numeric readings by display name and unit. Compare first and last dated readings. Dates without a time zone use UTC.
3. **Summarize** in `app/pipeline/runner.py`. Build the shared summary for tools and chat. `app/pipeline/report.py` formats the local report.
4. **Agent analysis** in `app/chat/agent.py`. FastAPI chat and CLI --llm share a LangChain agent. It discovers tools through langchain-mcp-adapters over an in-memory MCP session. The selected tool runs against the prepared patient and its result goes back to the model for the final answer. No separate server is needed.

## OpenRouter

Set `OPENROUTER_API_KEY` in the ignored `secrets.env` file alongside main.py. An existing environment variable takes precedence. Only `--llm` and chat POST requests send messages and selected tool evidence to OpenRouter and its routed providers. The default report, summary endpoint and MCP server work offline.

The agent uses `openrouter/free` for one tool selection and one answer. Each call requests at most 512 output tokens with optional reasoning disabled. Chat history is limited to 12 messages and 2,048 UTF-8 bytes. Tool evidence is capped at 4,096 bytes with a truncation notice. The answer prompt is limited to an estimated 2,048 tokens. Actual tokenization depends on the routed model. The response includes the selected `fhir_tool` and combined `usage`.

Run the opt-in live test with a small synthetic fixture in PowerShell.

```powershell
$env:RUN_LIVE_TEST = '1'
try { & $python -m unittest tests.test_pipeline.PipelineTest.test_live_chat -v }
finally { Remove-Item Env:RUN_LIVE_TEST }
```

This extracts a subset of R4. It skips unlinked records, nested observation components and nonnumeric values for statistics. It does no unit conversion or full schema validation.

## Connect a local chat interface

For an MCP client, generate a stdio configuration with the paths above and merge it into your client's settings.

```powershell
@{ mcpServers = @{ fhir = @{
    command = $python
    args = @((Resolve-Path main.py).Path, $bundle, '--mcp')
} } } | ConvertTo-Json -Depth 5
```

Standalone MCP clients see all nine tools. The built-in agent sends OpenRouter
one compact `fhir_lookup` schema listing their names. The model chooses an
operation and optional measurement name. LangChain forwards the call to the
original MCP tool, whose name appears in the chat response as `fhir_tool`.

| Tool | Arguments | Result |
|---|---|---|
| `fhir_counts` | None | Record totals |
| `fhir_summary` | None | Counts and historical condition and medication names |
| `fhir_conditions` | None | Conditions, onset and status |
| `fhir_medications` | None | Medication requests, dates and status |
| `fhir_encounters` | None | Visit types, dates and status |
| `fhir_observations` | `name` | First 50 numeric matches in bundle order and total count |
| `fhir_latest` | `name` | Most recent dated numeric match |
| `fhir_statistics` | `name` | Descriptive statistics by measurement and unit |
| `fhir_trends` | Optional `name` | First-to-last changes for groups with two or more dated readings |

Names match case-insensitive substrings. Use a specific name like `Body Weight`
to avoid matching other measurements. Analytics use all matching readings.
API and MCP startup prepare the patient once. Each analytics tool performs only
its requested calculation. Only the full HTTP summary and CLI report request
the complete cached statistics. Only CLI reports render Markdown.
The official SDK handles protocol negotiation and tool discovery over stdio.
No OpenRouter key is required for standalone MCP.

For a server-side HTTP client, run this command in the same PowerShell session.

```powershell
& $python main.py $bundle --api
```

Open http://127.0.0.1:8000/docs for the FastAPI interactive docs.
Use `GET /counts` for record totals or `GET /summary` for the complete summary.
Both work offline without model calls. For chat use base URL http://127.0.0.1:8000/v1 and disable streaming.
The server accepts user and assistant text messages only.
It controls the model and returns a single Chat Completions style text choice.
There is no model discovery, browser CORS support or stored conversation history.

Example live request from another terminal

```powershell
Invoke-RestMethod http://127.0.0.1:8000/v1/chat/completions -Method Post -ContentType application/json -Body '{"messages":[{"role":"user","content":"Show readings for weight"}],"stream":false}'
```
