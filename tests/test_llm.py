"""The Ollama client, with HTTP replaced by canned responses."""
import httpx
import pytest

from app import config
from app.llm import ModelUnavailable, Ollama, read_tool_calls


def reply_with(monkeypatch, response):
    sent = []

    def post(url, json, timeout):
        sent.append(json)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(httpx, "post", post)
    return sent


def test_chat_sends_fixed_settings(monkeypatch):
    sent = reply_with(monkeypatch, httpx.Response(200, json={"message": {"role": "assistant", "content": "hi"}}))
    assert Ollama().chat([], [])["content"] == "hi"
    assert sent[0]["options"]["temperature"] == 0 and sent[0]["options"]["num_ctx"] == config.NUM_CTX
    assert "format" not in sent[0]
    Ollama().chat([], [], schema={"type": "object"})
    assert sent[1]["format"] == {"type": "object"}


@pytest.mark.parametrize("response", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), httpx.Response(404, text="model not found")])
def test_server_problems_become_one_error(monkeypatch, response):
    reply_with(monkeypatch, response)
    with pytest.raises(ModelUnavailable):
        Ollama().chat([], [])


def test_unparseable_tool_call_is_retried_not_fatal(monkeypatch):
    reply_with(monkeypatch, httpx.Response(500, text="error parsing tool call"))
    assert read_tool_calls(Ollama().chat([], [])) == ([], True)


def test_status(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, timeout: httpx.Response(200, json={"models": [{"name": config.MODEL}] if "tags" in url else []}))
    assert Ollama().status() == {"server_reachable": True, "model_pulled": True, "model_loaded": False}

    def down(url, timeout):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "get", down)
    assert Ollama().status()["server_reachable"] is False


def test_two_calls_written_as_text():
    text = '<tool_call>{"name": "a", "arguments": {"x": {"y": 1}}}</tool_call> <tool_call>{"name": "b", "parameters": {}}</tool_call>'
    assert read_tool_calls({"content": text}) == ([{"name": "a", "arguments": {"x": {"y": 1}}}, {"name": "b", "arguments": {}}], False)
