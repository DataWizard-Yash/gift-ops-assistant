import logging
import threading
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import agent, config
from .data import dataset
from .llm import ModelUnavailable, Ollama
from .store import Store
from .tools import SCHEMAS

log = logging.getLogger("uvicorn.error")


class ChatRequest(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    tool_calls: list[dict] = Field(description="Each tool the model called, with its arguments and result")
    steps: int = Field(description="Model calls used")
    guard: Literal["passed", "corrected", "fallback"] = Field(description="Outcome of the answer check")
    seconds: float


def create_app(llm=None, db_path: str | None = None, warm_up: bool = True) -> FastAPI:
    llm = llm or Ollama()
    store = Store(db_path or config.DB_PATH)
    locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)  # one message at a time per session

    def load_model():
        try:  # same system prompt and schemas as real requests, so this also fills the prompt cache
            llm.chat(agent.build_messages([], "hello"), SCHEMAS)
            log.info("Model %s loaded", config.MODEL)
        except ModelUnavailable as e:
            log.warning("Model warm-up failed: %s", e)

    @asynccontextmanager
    async def lifespan(_):
        dataset()  # fail at startup if the data files are missing
        if warm_up:
            threading.Thread(target=load_model, daemon=True).start()
        yield

    app = FastAPI(title="GIFT City Ops Assistant", lifespan=lifespan)

    @app.post("/chat", response_model=ChatResponse, responses={503: {"description": "The model server is unavailable"}})
    def chat(req: ChatRequest):
        started = time.perf_counter()
        try:
            with locks[req.session_id]:
                r = agent.answer(llm, store, req.session_id, req.message)
        except ModelUnavailable as e:
            raise HTTPException(503, str(e)) from e
        return {"session_id": req.session_id, "answer": r.answer, "tool_calls": r.tool_calls, "steps": r.steps,
                "guard": r.guard, "seconds": round(time.perf_counter() - started, 1)}

    @app.get("/work-orders")
    def work_orders():
        return {"work_orders": store.work_orders()}

    @app.get("/health")
    def health():
        s = llm.status()
        body = {"status": "ok" if s["model_loaded"] else "model_not_loaded", "model": config.MODEL, **s}
        return JSONResponse(body, 200 if s["model_loaded"] else 503)

    return app
