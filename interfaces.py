"""Expose one prepared synthetic patient through MCP or FastAPI."""
import os
import time
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from mcp.server.fastmcp import FastMCP
from openai import OpenAIError
from pydantic import BaseModel, Field


def create_mcp(result):
    server = FastMCP("synthetic-fhir")

    @server.tool()
    def fhir_summary() -> dict[str, Any]:
        """Return historical conditions, medications, counts and numeric trends."""
        return result["summary"]

    @server.tool()
    def fhir_observations(name: str) -> dict[str, Any]:
        """Find up to 50 numeric readings by name substring, in bundle order."""
        query = name.strip().casefold()
        if not query:
            raise ValueError("Provide an observation name.")
        matches = [row for row in result["structured_data"]["observations"]
                   if row["numeric_value"] is not None and query in row["code"].casefold()]
        return {"total": len(matches), "readings": matches[:50]}

    return server


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)
    stream: Literal[False] = False


def create_app(result, chat):
    app = FastAPI(title="Synthetic FHIR R4")

    @app.get("/summary")
    def summary():
        return result["summary"]

    @app.post("/v1/chat/completions")
    def completions(body: ChatRequest):
        if not os.getenv("OPENAI_API_KEY"):
            raise HTTPException(503, "Set OPENAI_API_KEY to enable chat.")
        try:
            reply = chat(result["summary"], [m.model_dump() for m in body.messages])
        except OpenAIError as exc:
            raise HTTPException(502, "OpenAI request failed.") from exc
        return {
            "id": reply.id or f"chatcmpl-{uuid4().hex}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": reply.response_metadata.get("model_name", os.getenv("OPENAI_MODEL", "gpt-4o-mini")),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": reply.text},
                         "finish_reason": reply.response_metadata.get("finish_reason", "stop")}],
        }

    return app
