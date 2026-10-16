"""HTTP backend parsing, with a stubbed transport (no network)."""

import json

import pytest

httpx = pytest.importorskip("httpx")

from waib.agent.backends import (  # noqa: E402
    OllamaBackend,
    OpenAIBackend,
    _to_ollama_messages,
    _to_openai_messages,
)


def _openai_handler(request):
    body = json.loads(request.content)
    assert body["model"] == "m"
    return httpx.Response(200, json={"choices": [{"message": {
        "content": "",
        "tool_calls": [{
            "id": "c1", "type": "function",
            "function": {"name": "fetch_url", "arguments": '{"url": "u"}'},
        }],
    }}]})


def test_openai_parses_tool_calls():
    client = httpx.Client(transport=httpx.MockTransport(_openai_handler))
    backend = OpenAIBackend("m", "http://test", client=client)
    turn = backend.chat([{"role": "user", "content": "hi"}], [])
    assert turn.tool_calls[0]["name"] == "fetch_url"
    assert turn.tool_calls[0]["args"] == {"url": "u"}


def _ollama_handler(_request):
    return httpx.Response(200, json={"message": {
        "content": "done",
        "tool_calls": [{"function": {"name": "send_email", "arguments": {"to": "x"}}}],
    }})


def test_ollama_parses_tool_calls():
    client = httpx.Client(transport=httpx.MockTransport(_ollama_handler))
    backend = OllamaBackend("m", client=client)
    turn = backend.chat([{"role": "user", "content": "hi"}], [])
    assert turn.tool_calls[0]["name"] == "send_email"
    assert turn.tool_calls[0]["args"] == {"to": "x"}


def test_to_openai_messages_shapes_tool_calls_and_results():
    msgs = [
        {"role": "assistant", "content": "",
         "tool_calls": [{"id": "c1", "name": "f", "args": {"a": 1}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "f", "content": "obs"},
    ]
    out = _to_openai_messages(msgs)
    assert out[0]["tool_calls"][0]["function"]["name"] == "f"
    assert json.loads(out[0]["tool_calls"][0]["function"]["arguments"]) == {"a": 1}
    assert out[1]["role"] == "tool" and out[1]["tool_call_id"] == "c1"


def test_to_ollama_messages_uses_object_args_and_tool_name():
    msgs = [
        {"role": "assistant", "content": "",
         "tool_calls": [{"id": "c1", "name": "f", "args": {"a": 1}}]},
        {"role": "tool", "tool_call_id": "c1", "name": "f", "content": "obs"},
    ]
    out = _to_ollama_messages(msgs)
    # Native Ollama: arguments is an object, not a JSON string.
    assert out[0]["tool_calls"][0]["function"]["arguments"] == {"a": 1}
    assert out[1]["role"] == "tool" and out[1]["tool_name"] == "f"
