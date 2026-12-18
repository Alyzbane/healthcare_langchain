# Synthetic FHIR R4 MVP

Python 3.12 with FastAPI, Uvicorn, the official MCP Python SDK and LangChain OpenAI. One local synthetic patient per process.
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
4. **Agent analysis** in `app/chat/agent.py`. FastAPI chat and CLI --llm share a LangChain agent. It discovers both tools through langchain-mcp-adapters over an in-memory MCP session. The selected tool runs against the prepared patient and its result goes back to the model for the final answer. No separate server is needed.

The default mock works without credentials, even if a key is present. Ask "Show readings for weight" or "Observations for glucose" to search numeric readings. Other questions return counts and means. This simulates tool selection with fixed patterns. For model-driven routing, explicitly add --live-openai to --api or --llm and set OPENAI_API_KEY. OPENAI_MODEL defaults to gpt-4o-mini. Live mode sends chat and selected tool data to OpenAI.

This extracts a subset of R4. It skips unlinked records, nested observation components and nonnumeric values for statistics. It does no unit conversion or full schema validation.

## Connect a local chat interface

For an MCP client, generate a stdio configuration with the paths above and merge it into your client's settings.

```powershell
@{ mcpServers = @{ fhir = @{
    command = $python
    args = @((Resolve-Path main.py).Path, $bundle, '--mcp')
} } } | ConvertTo-Json -Depth 5
```

The client supplies the model. It can call fhir_summary with {} and
fhir_observations with {"name":"weight"} for up to 50 matching numeric readings.
The official SDK handles protocol negotiation and tool discovery over stdio.
No OpenAI key is required for MCP.

For a server-side HTTP client, run this command in the same PowerShell session.

```powershell
& $python main.py $bundle --api
```

Open http://127.0.0.1:8000/docs for the FastAPI interactive docs.
GET http://127.0.0.1:8000/summary works offline. Use base URL http://127.0.0.1:8000/v1 and disable streaming.
The server accepts user and assistant text messages only.
It controls the model and returns a single Chat Completions style text choice.
There is no model discovery, browser CORS support or stored conversation history.

Example mock request from another terminal

```powershell
Invoke-RestMethod http://127.0.0.1:8000/v1/chat/completions -Method Post -ContentType application/json -Body '{"messages":[{"role":"user","content":"Show readings for weight"}],"stream":false}'
```
