# Running the app

From the repository root in PowerShell, install the dependencies and select a
Synthea patient. Replace the sample path if your dataset is elsewhere.

```powershell
uv venv .venv --python 3.12
uv pip install -r requirements.txt
$patient = (Get-ChildItem .\synthea_sample_data_fhir_latest\Brain142*.json | Select-Object -First 1).FullName
uv run python main.py $patient --api
```

Open [Swagger UI](http://127.0.0.1:8000/docs). The API runs on loopback without authentication.

| Endpoint | Purpose |
|---|---|
| `GET /counts` | Record totals |
| `GET /summary` | History, completeness, statistics and trends |
| `POST /v1/chat/completions` | Non-streaming chat with tool selection and token usage |

For chat or `--llm`, set `OPENROUTER_API_KEY` in `secrets.env` at the repository root.
Both GET endpoints work offline. Try this request body in Swagger UI.

```json
{"messages":[{"role":"user","content":"What was the latest body weight?"}]}
```

## Other commands

- `uv run python main.py $patient` generates an [offline report](pipeline/README.md). Add `--llm` for live analysis.
- `uv run python main.py $patient --mcp` serves [MCP tools](chat/README.md) over standard input and output.
- `uv run python -m unittest -v` runs the offline tests. Set `RUN_LIVE_TEST=1` to include the OpenRouter test.
