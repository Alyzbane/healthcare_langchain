# Chat and MCP

[FastMCP](fhir_tools.py) defines nine read-only tools. Both modes use the same
tool definitions and load one patient per process.

## Connect another model

Use a local MCP client that supports **stdio**. The client launches the Python
process, discovers the tools and passes results to its own model. FastAPI and
an OpenRouter key are unnecessary for this mode.

After [setup](../README.md), run this in PowerShell from the repository root
with `$patient` set. It prints a configuration for clients using `mcpServers`.

```powershell
@{ mcpServers = @{ fhir = @{
    command = (Resolve-Path .venv\Scripts\python.exe).Path
    args = @((Resolve-Path main.py).Path, $patient, '--mcp')
} } } | ConvertTo-Json -Depth 5
```

Merge the generated entry into the client's MCP settings. Ask "What was the
latest body weight?" or call `fhir_latest` with `{"name":"Body Weight"}`.
A client that accepts only an HTTP MCP URL cannot use this stdio server directly.

## Built-in chat

With `--api` or `--llm`, the [LangChain agent](agent.py) opens an in-memory MCP
session. OpenRouter selects an operation through one compact `fhir_lookup`
schema. LangChain runs the selected tool locally and sends the evidence back
to OpenRouter for the answer. No separate server process is needed.

| Tools | Input |
|---|---|
| `fhir_counts`, `fhir_summary` | None |
| `fhir_conditions`, `fhir_medications`, `fhir_encounters` | None |
| `fhir_observations`, `fhir_latest`, `fhir_statistics` | Measurement `name` |
| `fhir_trends` | Optional `name`. Omit for all measurements. |

Names match case-insensitive substrings. Use a specific label such as `Body Weight`.
The MCP overview includes counts and history. Use [GET /summary](../README.md) for full analytics.
