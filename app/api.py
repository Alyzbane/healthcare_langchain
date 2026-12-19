"""Expose one prepared synthetic patient through FastAPI."""
import time
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.chat.agent import MODEL, MAX_HISTORY_BYTES, InferenceError, answer


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1, max_length=12)
    stream: Literal[False] = False


def create_app(patient):
    app = FastAPI(title="Synthetic FHIR R4")

    @app.get("/summary")
    def summary():
        return patient.summary

    @app.get("/counts")
    def counts():
        return patient.data["record_counts"]

    @app.post("/v1/chat/completions")
    async def completions(body: ChatRequest):
        if sum(len(m.content.encode()) for m in body.messages) > MAX_HISTORY_BYTES:
            raise HTTPException(413, "Chat history exceeds 2048 UTF-8 bytes.")
        try:
            reply = await answer(patient, [m.model_dump() for m in body.messages])
        except InferenceError as exc:
            raise HTTPException(502, str(exc)) from exc
        return {
            "id": reply.id or f"chatcmpl-{uuid4().hex}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": reply.response_metadata.get("model_name", MODEL),
            "usage": reply.response_metadata["usage"],
            "fhir_tool": reply.response_metadata["fhir_tool"],
            "choices": [{"index": 0, "message": {"role": "assistant", "content": reply.text},
                         "finish_reason": reply.response_metadata.get("finish_reason", "stop")}],
        }

    return app
