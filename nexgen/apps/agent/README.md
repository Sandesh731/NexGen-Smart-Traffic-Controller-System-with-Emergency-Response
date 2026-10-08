# NexGen Agent

This project contains a local Microsoft Agent Framework agent for the NexGen
Smart Traffic Controller System.

## Local run

```bash
python -m venv .venv
. .venv/bin/activate  # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app/main.py
python app/main.py --serve
```

The HTTP endpoint is available at <http://localhost:8000/chat> and health
check at <http://localhost:8000/health>.

Production hardening defaults:

- `APP_ENV=production`
- `HOST=0.0.0.0`
- `PORT=8000`
- `LOG_LEVEL=INFO`
- `/health` and `/ready` endpoints for operational checks

With Docker Compose, the app is exposed through a local reverse proxy on
<http://localhost:8080> and directly on <http://localhost:8000>.

## Deploy to Render

The repository-root `render.yaml` defines a Docker web service using this
app's Dockerfile and `/ready` health check. This agent directory is the
deployment repository root.

1. Push the repository to GitHub or another Git provider supported by Render.
2. In Render, create a new Blueprint and connect the repository containing
   `render.yaml`.
3. Deploy the `nexgen-agent` service. Render provides the public HTTPS URL
   after the first healthy deploy.

The Blueprint uses Render's free web-service plan. Free services can spin down
when idle, so choose a paid always-on plan in Render for production
availability. This service does not include the local Docker Compose Ollama
container. Without a model endpoint configured, `/chat` intentionally responds
in simulation-safe mode. To use a real model, configure `OPENAI_BASE_URL`,
`OPENAI_MODEL`, and, when required, `OPENAI_API_KEY` in the Render dashboard
with an endpoint reachable from Render. Never commit provider credentials.
Production chat requests require `Authorization: Bearer <CHAT_API_TOKEN>`.
Render generates this token from the Blueprint; retrieve it securely from the
service environment settings and provide it only to trusted clients.

## No-subscription deployment option

This app can run without a paid Azure or OpenAI subscription by connecting to a
local OpenAI-compatible model server such as Ollama.

1. Install Ollama and pull a model locally:

```bash
ollama pull llama3.2
```

1. Point the app at the local model endpoint:

```env
OPENAI_BASE_URL=http://host.docker.internal:11434/v1
OPENAI_MODEL=llama3.2
OPENAI_API_KEY=local-dev-key
```

1. Run the app normally.

If you are using the Docker Compose deployment, the reverse proxy is available
on port 8080 while the app remains on port 8000 internally.

The agent will use the local model instead of the built-in simulation-safe
fallback when a valid local endpoint is available.

## Configuration

Set `OPENAI_API_KEY` or a compatible Azure/OpenAI endpoint before running
against a remote model.

Example:

```bash
copy .env.example .env
# then edit .env with your local or Azure settings
```

Optional Azure settings:

```env
AZURE_OPENAI_ENDPOINT=https://<resource>.openai.azure.com/
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_API_VERSION=2024-10-21
OPENAI_MODEL=gpt-4o-mini
```

If no model credentials are configured, the app stays in simulation-safe mode
and returns a safe advisory instead of claiming live control.

## Production-ready deployment notes

This project is intentionally built to stay in a simulation-only posture and
never claim control of live public traffic signals. For a public deployment
target, place this service behind a managed ingress, TLS termination, and a
platform-specific reverse proxy, while keeping the app logic restricted to
approved simulation workflows and operator approvals.

## Safety note

This application is intentionally limited to simulation-only traffic
coordination workflows. It does not control real public traffic signals.
