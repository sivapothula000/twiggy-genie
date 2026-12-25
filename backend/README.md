# TWIGGY GENIE Backend - Phase 1

## Windows PowerShell setup

```powershell
cd C:\6136\PLACEMENTS-2026\WHATSAPP\ACCIOJOB\twiggy-genie\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python seed_database.py
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Tests

```powershell
cd C:\6136\PLACEMENTS-2026\WHATSAPP\ACCIOJOB\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
pytest -q
```

Set a strong `JWT_SECRET` in `.env` for non-development use. The supplied dataset is read from `DATASET_DIR` (default is the project `dataset` directory).

## Phase 4 agent

Configure an OpenAI-compatible provider in `backend/.env`:

```text
LLM_PROVIDER=openai-compatible
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=...
LLM_MODEL=gpt-4o-mini
MCP_URL=http://127.0.0.1:8000/mcp/
```

The agent API is `POST /api/agent/chat` and requires the same Bearer JWT as MCP tools.
If `LLM_API_KEY` is absent, the agent safely returns 503 rather than fabricating a response.

## MCP Server

The official Python MCP SDK Streamable HTTP server is mounted by FastAPI at `/mcp/`.
Clients that request `/mcp` receive a normal trailing-slash redirect.

```powershell
cd C:\6136\PLACEMENTS-2026\WHATSAPP\ACCIOJOB\twiggy-genie\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Every MCP request requires `Authorization: Bearer <JWT>`.

Example evaluation token:

```powershell
$body = @{
  diet = "veg"
  allergens = @("peanut")
  city = "Bengaluru"
  budget = 500
} | ConvertTo-Json
$result = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/eval/token `
  -ContentType "application/json" -Body $body
$result.token
```

Compatible Streamable HTTP MCP client configuration example:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "type": "streamable-http",
      "url": "http://127.0.0.1:8000/mcp/",
      "headers": {
        "Authorization": "Bearer <EVALUATION_OR_LOGIN_JWT>"
      }
    }
  }
}
```

The included `tests_mcp_client.py` performs official SDK initialization, tool discovery and invocation of all eight tools.
