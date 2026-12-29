from fastapi.testclient import TestClient

from app.llm import ModelUnavailable
from app.main import create_app
from tests.conftest import FakeLLM, call, say

ORDER = call("create_work_order", building="GIFT-D1", sop_id="SOP-H02", summary="High chilled water")


def client(tmp_path, *replies, llm=None):
    return TestClient(create_app(llm or FakeLLM(*replies), str(tmp_path / "ops.db"), warm_up=False))


def test_chat_returns_answer_and_tool_calls(tmp_path):
    c = client(tmp_path, call("get_building", building="GIFT-D1"), say("It is a data centre run by Vikram Desai."))
    body = c.post("/chat", json={"session_id": "a", "message": "What is GIFT-D1?"}).json()
    assert body["answer"].startswith("It is a data centre")
    assert body["tool_calls"][0]["name"] == "get_building"
    assert body["tool_calls"][0]["arguments"] == {"building": "GIFT-D1"}


def test_work_orders_and_session_survive_restart(tmp_path):
    client(tmp_path, ORDER, say("Raised.")).post("/chat", json={"session_id": "a", "message": "Raise a work order for the chiller"})
    llm = FakeLLM(say("Nothing else."))
    restarted = client(tmp_path, llm=llm)
    assert restarted.get("/work-orders").json()["work_orders"][0]["priority"] == "P1"
    restarted.post("/chat", json={"session_id": "a", "message": "Anything else?"})
    assert "WO-0001" in llm.requests[0][-1]["content"]


def test_sessions_are_separate(tmp_path):
    llm = FakeLLM(call("get_building", building="GIFT-D1"), say("Vikram Desai."))
    c = client(tmp_path, llm=llm)
    c.post("/chat", json={"session_id": "a", "message": "Who runs GIFT-D1?"})
    c.post("/chat", json={"session_id": "b", "message": "Who runs it?"})
    assert "Vikram" not in str(llm.requests[2])


def test_bad_input_and_model_down(tmp_path):
    c = client(tmp_path, ModelUnavailable("down"))
    assert c.post("/chat", json={"session_id": "a"}).status_code == 422
    assert c.post("/chat", json={"session_id": "a", "message": "hi"}).status_code == 503


def test_health(tmp_path):
    c = client(tmp_path, say("x"))
    assert c.get("/health").json()["model_loaded"] is True
