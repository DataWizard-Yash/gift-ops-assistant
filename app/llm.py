"""Thin client for a local Ollama server, plus recovery of tool calls that arrive as plain text."""
import json
import re

import httpx

from . import config

# Granite writes "GIFT\u2011T1" and "Tower\u202f1" with typographic characters. Phones send curly quotes.
PLAIN = str.maketrans({**dict.fromkeys("\u2010\u2011\u2212", "-"), **dict.fromkeys("\u00a0\u2007\u2009\u202f", " "), "\u2018": "'", "\u2019": "'",
                       "\u200b": None, "\u2060": None, **{chr(0x2080 + d): str(d) for d in range(10)}})  # PM\u2082.5


def plain(text: str) -> str:
    """Swaps look-alike hyphens, spaces and apostrophes for the keyboard ones, so every later check sees the same text."""
    return text.translate(PLAIN)


class ModelUnavailable(Exception):
    pass


class Ollama:
    def chat(self, messages: list[dict], tools: list[dict], schema: dict | None = None) -> dict:
        """With a schema, Ollama can only produce JSON that fits it."""
        body = {"model": config.MODEL, "messages": messages, "tools": tools, "stream": False, "keep_alive": -1,
                "options": {"temperature": 0, "seed": 7, "num_ctx": config.NUM_CTX, "num_predict": config.NUM_PREDICT}}
        if schema:
            body["format"] = schema
        try:
            r = httpx.post(f"{config.OLLAMA_URL}/api/chat", json=body, timeout=config.LLM_TIMEOUT_S)
        except httpx.HTTPError as e:
            raise ModelUnavailable(f"Cannot reach the model server: {type(e).__name__}") from e
        if r.status_code == 500 and "tool" in r.text.lower():  # Ollama could not parse the model's tool call
            return {"role": "assistant", "content": "<tool_call>unparseable"}
        if r.status_code != 200:
            raise ModelUnavailable(f"Model server returned {r.status_code}: {r.text[:200]}")
        return r.json()["message"]

    def status(self) -> dict:
        try:
            pulled = [m["name"] for m in httpx.get(f"{config.OLLAMA_URL}/api/tags", timeout=5).json()["models"]]
            loaded = [m["name"] for m in httpx.get(f"{config.OLLAMA_URL}/api/ps", timeout=5).json()["models"]]
        except (httpx.HTTPError, KeyError, ValueError):
            return {"server_reachable": False, "model_pulled": False, "model_loaded": False}
        return {"server_reachable": True, "model_pulled": config.MODEL in pulled, "model_loaded": config.MODEL in loaded}


def read_tool_calls(message: dict) -> tuple[list[dict], bool]:
    """Returns (calls, malformed). Small models sometimes write the call as text instead of using the API field."""
    if message.get("tool_calls"):
        return [{"name": c["function"].get("name", ""), "arguments": c["function"].get("arguments") or {}}
                for c in message["tool_calls"]], False
    text = (message.get("content") or "").strip()
    if re.fullmatch(r"\W*[a-z]+(_[a-z]+)+\W*", text):  # only a tool name, e.g. "create_work_order"
        return [], True
    if "<tool_call>" not in text and not (text.startswith(("{", "[", "```")) and '"name"' in text):
        return [], False
    calls: list[dict] = []
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        if calls and m.start() < calls[-1]["end"]:
            continue
        try:
            obj, end = decoder.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and "name" in obj:
            calls.append({"name": str(obj["name"]), "arguments": obj.get("arguments", obj.get("parameters", {})), "end": end})
    return [{"name": c["name"], "arguments": c["arguments"]} for c in calls], not calls
