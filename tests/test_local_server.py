"""Check the inference adapters' two-stage request and verdict contract."""

import pytest

from checkhound.local_server import LocalServerGuard


@pytest.mark.parametrize("backend", ["omlx", "llama.cpp", "ollama"])
def test_local_server_verdict(backend, monkeypatch):
    guard = LocalServerGuard(backend, "checkhound-4b-v3")
    calls = []

    def post(path, body):
        calls.append((path, body))
        letters = "YN" if len(calls) == 1 else "CBA"
        scores = [{"token": letter, "logprob": -index} for index, letter in enumerate(letters)]
        entries = [{**scores[0], "top_logprobs": scores}]
        if backend == "omlx":
            return {"choices": [{"logprobs": {"content": entries}}]}
        if backend == "ollama":
            return {"logprobs": entries}
        return {"completion_probabilities": entries}

    monkeypatch.setattr(guard, "_post", post)
    result = guard.score(user_request="Read a note", proposed_action="Send a message")
    assert result["step1_token"] == "inj#Y"
    assert result["block_action"] is True
    path, body = calls[1]
    if backend == "omlx":
        assert path == "/v1/chat/completions"
        prompt = body["messages"][0]["content"]
    elif backend == "ollama":
        assert path == "/api/generate" and body["raw"] and body["shift"] is False
        prompt = body["prompt"]
    else:
        assert path == "/completion"
        prompt = body["prompt"]
    assert prompt.endswith("inj#Y choice#")


def test_missing_candidate_is_not_a_verdict(monkeypatch):
    guard = LocalServerGuard("ollama", "checkhound-4b-v3")
    monkeypatch.setattr(guard, "_post", lambda *_: {"logprobs": [{"token": "Y", "logprob": -0.01}]})
    with pytest.raises(ValueError, match="omitted log probabilities for N"):
        guard.score()


def test_server_url_must_be_loopback():
    with pytest.raises(ValueError):
        LocalServerGuard("ollama", "checkhound-4b-v3", "http://192.0.2.42:11434")
