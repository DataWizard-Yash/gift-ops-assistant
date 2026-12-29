import json

import pytest

from app.agent import Context
from app.store import Store


class FakeLLM:
    """Plays back scripted replies and records every request."""

    def __init__(self, *replies):
        self.replies, self.requests = list(replies), []

    def chat(self, messages, tools, schema=None):
        self.requests.append(json.loads(json.dumps(messages)))
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return r

    def status(self):
        return {"server_reachable": True, "model_pulled": True, "model_loaded": True}


def say(text):
    return {"role": "assistant", "content": text}


def call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": name, "arguments": args}}]}


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "t.db"))


@pytest.fixture
def ctx(store):
    return Context(store, "s1", may_create=True)
