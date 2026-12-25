# Twiggy Genie

Twiggy Genie is an AI-powered food ordering platform backed by FastAPI, SQLAlchemy, SQLite, the official Python MCP SDK, Gemini-compatible LLM configuration, and React/Vite/Tailwind.

## Features

- JWT-authenticated users, evaluation tokens, and profiles
- Restaurant search and menu retrieval
- Carts, previews, confirmation-based placement, tracking, and cancellation
- Diet and allergen validation
- Persistent order lifecycle
- Streamable HTTP MCP server with authenticated commerce tools
- Backend-hosted LLM agent with MCP tool execution
- Responsive React interface

## Architecture

The React frontend calls FastAPI REST and agent APIs. The backend agent discovers and invokes existing MCP tools using the official Python MCP client. MCP tools reuse Phase 1-4 commerce, safety, database, and ownership services; no frontend or LLM operation bypasses backend enforcement.

```text
React/Vite
   -> FastAPI REST/Agent
      -> official MCP client
         -> Streamable HTTP MCP
            -> commerce services + SQLAlchemy
```

## Technology

- React, Vite, Tailwind CSS, Lucide React
- FastAPI, Pydantic, SQLAlchemy, SQLite
- Python MCP SDK
- OpenAI-compatible Gemini configuration
- Pytest

## Project structure

```text
backend/
  app/api/
  app/core/
  app/models/
  app/mcp_server/
  app/services/
  tests/
dataset/
frontend/
  src/
```

## Prerequisites

- Python 3.11+
- Node.js and npm
- A configured Gemini API key

## Backend setup

Windows PowerShell:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python seed_database.py
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Set a strong `JWT_SECRET` and server-side `LLM_API_KEY` in `backend/.env`. Never commit `.env`.

## Environment variables

```text
DATABASE_URL=sqlite:///./twiggy.db
JWT_SECRET=<server-secret>
LLM_PROVIDER=openai-compatible
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_API_KEY=<server-secret>
LLM_MODEL=gemini-3.5-flash-lite
MCP_URL=http://127.0.0.1:8000/mcp/
DELIVERY_SPEED_KMH=30
ORDER_TRANSITION_SECONDS=60
```

Model identifiers and provider availability can change. Verify the selected model for the configured API key/project.

## Frontend setup

```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1
```

Open `http://127.0.0.1:5173` or the port shown by Vite. Set `VITE_API_URL` if the backend is not at `http://127.0.0.1:8000`.

## MCP

The MCP Streamable HTTP endpoint is mounted at `http://127.0.0.1:8000/mcp/`. Every MCP request requires `Authorization: Bearer <JWT>`.

## Testing

```powershell
cd backend
pytest -q
python -m compileall app

cd ..\frontend
npm run build
```

## API documentation

FastAPI documentation:

`http://127.0.0.1:8000/docs`

OpenAPI:

`http://127.0.0.1:8000/openapi.json`

## Deployment

No production deployment URL is assumed. Deploy behind HTTPS, provide environment variables through the host secret manager, configure frontend/backend origins explicitly, and use a persistent production database appropriate for the deployment environment.
