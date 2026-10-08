import asyncio
import hmac
import logging
import os
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from dotenv import load_dotenv

from agent_framework import Agent, ChatResponse, Message
from agent_framework.openai import OpenAIChatClient


ROOT = Path(__file__).resolve().parent.parent
for parent in [ROOT, ROOT.parent, ROOT.parent.parent, ROOT.parent.parent.parent]:
    env_candidate = parent / ".env"
    if env_candidate.exists():
        load_dotenv(env_candidate)


def configure_logging() -> None:
    log_level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    valid_levels = {"DEBUG": logging.DEBUG, "INFO": logging.INFO, "WARNING": logging.WARNING, "ERROR": logging.ERROR, "CRITICAL": logging.CRITICAL}
    level = valid_levels.get(log_level_name, logging.INFO)
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s", force=True)


configure_logging()
logger = logging.getLogger("nexgen.agent")


class LocalSafetyChatClient:
    """Fallback client for local testing when no external model key is configured."""

    additional_properties: dict[str, object] = {}

    @staticmethod
    def build_response_text(user_text: str) -> str:
        base = (
            "This is a simulation-only emergency traffic coordination assistant. "
            "It does not control real public traffic signals and is designed for approved, "
            "non-live coordination workflows with operator approval, audit logging, and fail-safe behavior."
        )
        if "signal" in user_text.lower() or "traffic" in user_text.lower():
            return base
        return (
            "NexGen is operating in a simulation-only mode for emergency response coordination. "
            "It supports auditability, approval workflows, and local safe testing without controlling live public signals."
        )

    def get_response(self, messages, *, stream=False, options=None, **kwargs):
        user_text = ""
        if isinstance(messages, str):
            user_text = messages
        else:
            for msg in messages:
                if isinstance(msg, dict):
                    role = msg.get("role")
                    content = msg.get("content")
                elif isinstance(msg, Message):
                    role = msg.role
                    content = msg.contents
                else:
                    continue
                if role == "user":
                    user_text = str(content)
                    break

        async def _response():
            return ChatResponse(
                messages=[Message(role="assistant", contents=[self.build_response_text(user_text)])],
                response_id="local-safety-fallback",
            )

        return _response()


def build_safe_agent_response(user_text: str) -> str:
    return LocalSafetyChatClient.build_response_text(user_text)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="User message to send to the NexGen agent.")


class ChatResponseEnvelope(BaseModel):
    response: str
    mode: str
    status: str = "ok"


def get_runtime_mode() -> str:
    if os.getenv("OPENAI_API_KEY") or os.getenv("AZURE_OPENAI_ENDPOINT") or os.getenv("OPENAI_BASE_URL"):
        return "real-model"
    return "simulation-safe"


def get_runtime_details() -> dict[str, str]:
    return {
        "environment": os.getenv("APP_ENV", "local"),
        "mode": get_runtime_mode(),
        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    }


app = FastAPI(title="NexGen Safety Coordinator", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, Any]:
    runtime = get_runtime_details()
    return {
        "status": "ok",
        "mode": runtime["mode"],
        "environment": runtime["environment"],
        "model": runtime["model"],
        "safety_note": "Simulation-only coordination; no live public traffic control.",
    }


@app.get("/ready")
async def ready() -> dict[str, Any]:
    runtime = get_runtime_details()
    return {
        "status": "ok",
        "ready": True,
        "mode": runtime["mode"],
        "environment": runtime["environment"],
        "model": runtime["model"],
    }


@app.post("/chat", response_model=ChatResponseEnvelope)
async def chat(
    request: ChatRequest,
    authorization: str | None = Header(default=None),
) -> ChatResponseEnvelope:
    expected_token = os.getenv("CHAT_API_TOKEN")
    production = os.getenv("APP_ENV", "").lower() == "production"
    if not expected_token and production:
        raise HTTPException(status_code=503, detail="Chat authentication is not configured.")
    if expected_token:
        scheme, separator, supplied_token = (authorization or "").partition(" ")
        if (
            scheme.lower() != "bearer"
            or not separator
            or not hmac.compare_digest(supplied_token, expected_token)
        ):
            raise HTTPException(
                status_code=401,
                detail="A valid bearer token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    logger.info("Chat request received; environment=%s", os.getenv("APP_ENV", "local"))
    try:
        agent = create_agent()
        response = await agent.run(request.message)
        output = str(response)
        mode = get_runtime_mode()
    except Exception as exc:  # pragma: no cover - fallback path
        logger.exception("Agent execution failed; returning simulation-safe fallback. Error: %s", exc)
        output = build_safe_agent_response(request.message)
        mode = "simulation-safe"
    return ChatResponseEnvelope(response=output, mode=mode)


def create_agent() -> Agent:
    api_key = os.getenv("OPENAI_API_KEY")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    base_url = os.getenv("OPENAI_BASE_URL")
    azure_endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION")
    use_local_model = bool(base_url)

    provider_name = "local-safety"

    if api_key or azure_endpoint or use_local_model:
        provider_name = "azure-openai" if azure_endpoint else "openai-compatible"
        client_kwargs = {"model": model, "base_url": base_url}
        if azure_endpoint:
            client_kwargs["azure_endpoint"] = azure_endpoint
            if api_version:
                client_kwargs["api_version"] = api_version
            client_kwargs["api_key"] = api_key or os.getenv("AZURE_OPENAI_API_KEY")
        else:
            client_kwargs["api_key"] = api_key or "local-dev-key"

        client = OpenAIChatClient(**client_kwargs)
    else:
        client = LocalSafetyChatClient()

    logger.info("Agent configured with provider=%s model=%s", provider_name, model)

    return Agent(
        client=client,
        name=os.getenv("AGENT_NAME", "NexGen Safety Coordinator"),
        instructions=(
            os.getenv(
                "AGENT_INSTRUCTIONS",
                "You are a safety coordination assistant for a simulation-only emergency traffic platform. "
                "Do not claim you can control real public traffic signals.",
            )
        ),
    )


async def run_sample_prompt() -> str:
    agent = create_agent()
    user_prompt = os.getenv(
        "AGENT_TEST_PROMPT",
        "Explain the operational scope of the NexGen simulation-only traffic safety platform.",
    )
    try:
        response = await agent.run(user_prompt)
        return str(response)
    except Exception:
        return build_safe_agent_response(user_prompt)


async def main() -> None:
    try:
        response = await run_sample_prompt()
        print("\nAgent response:\n")
        print(response)
    except Exception as exc:  # pragma: no cover - local runtime verification path
        print(f"Agent startup/runtime error: {exc}")
        raise


def serve_app() -> None:
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    logger.info("Starting NexGen app on %s:%s in %s mode", host, port, os.getenv("APP_ENV", "local"))
    uvicorn.run(app, host=host, port=port, log_config=None)


if __name__ == "__main__":
    if "--serve" in sys.argv:
        serve_app()
    else:
        asyncio.run(main())
