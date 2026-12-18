"""Expose one prepared synthetic patient through FastAPI."""
import time
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from openai import OpenAIError
from pydantic import BaseModel, Field

from app.chat.agent import answer


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)
    stream: Literal[False] = False


def create_app(result, live=False):
    app = FastAPI(title="Synthetic FHIR R4")

    @app.get("/summary")
    def summary():
        return result["summary"]

    @app.post("/v1/chat/completions")
    async def completions(body: ChatRequest):
        try:
            reply = await answer(result, [m.model_dump() for m in body.messages], live)
        except* OpenAIError as exc:
            raise HTTPException(502, "OpenAI request failed.") from exc
        return {
            "id": reply.id or f"chatcmpl-{uuid4().hex}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": reply.response_metadata.get("model_name", "mock-fhir"),
            "choices": [{"index": 0, "message": {"role": "assistant", "content": reply.text},
                         "finish_reason": reply.response_metadata.get("finish_reason", "stop")}],
        }

    return app
