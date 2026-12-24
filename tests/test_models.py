"""The model adapters against a stand-in server: the request has the right shape and the reply is read correctly."""

import json

import pytest

from codebase_qa import models

httpx = pytest.importorskip("httpx2")  # the HTTP library both clients are built on


def stand_in(monkeypatch, module, client, reply):
    """Replaces the network below the real client library and returns the requests that were sent."""
    sent = []

    def answer(request):
        sent.append((request, json.loads(request.content)))
        return httpx.Response(200, json=reply)

    http = httpx.Client(transport=httpx.MockTransport(answer))
    real = getattr(module, client)
    monkeypatch.setattr(module, client, lambda: real(api_key="not-a-key", http_client=http))
    return sent


def claude_reply(**changes):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": "It is in [2]."}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    } | changes


def test_claude(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    sent = stand_in(monkeypatch, anthropic, "Anthropic", claude_reply())
    assert models.load("claude")("rules", "question") == "It is in [2]."
    request, body = sent[0]
    assert request.url.path == "/v1/messages"
    assert body["model"] == "claude-opus-5-6" and body["system"] == "rules"
    assert body["messages"] == [{"role": "user", "content": "question"}]


def test_claude_refusal(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    stand_in(monkeypatch, anthropic, "Anthropic", claude_reply(stop_reason="refusal", content=[]))
    assert models.load("claude")("rules", "question") == "The model declined to answer."


def test_openai_compatible(monkeypatch):
    openai = pytest.importorskip("openai")
    message = {"role": "assistant", "content": "It is in [1]."}
    reply = {
        "id": "1",
        "object": "chat.completion",
        "created": 1,
        "model": "m",
        "choices": [{"index": 0, "finish_reason": "stop", "message": message}],
    }
    sent = stand_in(monkeypatch, openai, "OpenAI", reply)
    assert models.load("openai:some-model")("rules", "question") == "It is in [1]."
    assert sent[0][1]["model"] == "some-model"
    assert [m["role"] for m in sent[0][1]["messages"]] == ["system", "user"]


def test_settings():
    assert models.load("") is None
    with pytest.raises(ValueError):
        models.load("something else")
