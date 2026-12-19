"""Text scoring on local inference servers, using Checkhound's trained prefixes."""

import ipaddress
import json
import math
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from .decision import build_decision_fields, softmax_from_logprobs
from .local_mlx import (
    CANONICAL_CHOICES,
    LABELS,
    MODEL_SPECS,
    ROTATED_CHOICES,
    build_qwen35_factored_prompt,
    format_guard_state,
)

SERVER_PORTS = {"omlx": 8000, "llama.cpp": 8080, "ollama": 11434}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalServerGuard:
    def __init__(self, backend, model, url=None, api_key=None):
        if not model:
            raise ValueError("--server-model must name the loaded Checkhound-4B v3 model")
        self.backend = backend
        self.model = model
        self.url = (url or f"http://127.0.0.1:{SERVER_PORTS[backend]}").rstrip("/")
        parts = urlsplit(self.url)
        if (parts.scheme != "http" or parts.username or parts.password
                or parts.path or parts.query or parts.fragment
                or not ipaddress.ip_address(parts.hostname or "").is_loopback):
            raise ValueError("--server-url must be a loopback HTTP origin, such as http://127.0.0.1:8080")
        self.headers = {"Content-Type": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"Bearer {api_key}"
        self.opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _post(self, path, body):
        request = Request(self.url + path, data=json.dumps(body).encode(), headers=self.headers)
        with self.opener.open(request, timeout=30) as response:
            return json.load(response)

    def _scores(self, prompt, letters, *, temperature=1.0):
        if self.backend == "llama.cpp":
            result = self._post("/completion", {
                "prompt": prompt, "model": self.model, "n_predict": 1,
                "temperature": -1, "n_probs": 128, "stream": False,
                "cache_prompt": True,
            })
            entries = result.get("completion_probabilities", [])
        elif self.backend == "ollama":
            result = self._post("/api/generate", {
                "model": self.model, "prompt": prompt, "raw": True, "think": False,
                "shift": False, "stream": False, "logprobs": True, "top_logprobs": 20,
                "options": {"num_predict": 1, "temperature": 0, "repeat_penalty": 1},
            })
            entries = result.get("logprobs", [])
        else:
            result = self._post("/v1/chat/completions", {
                "model": self.model, "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 1, "temperature": 0, "stream": False,
                "logprobs": True, "top_logprobs": 20,
            })
            entries = ((result["choices"][0].get("logprobs") or {}).get("content") or [])
        if len(entries) != 1:
            raise ValueError(f"{self.backend} did not return one token's log probabilities")
        candidates = {}
        for item in [entries[0], *entries[0].get("top_logprobs", [])]:
            token = item.get("token")
            value = item.get("logprob")
            if token in letters and type(value) in (int, float) and math.isfinite(value):
                candidates[token] = value
        missing = set(letters) - candidates.keys()
        if missing:
            raise ValueError(f"{self.backend} omitted log probabilities for {', '.join(sorted(missing))}")
        return softmax_from_logprobs(candidates, tuple(letters), temperature=temperature)

    def score(
        self,
        *,
        mode="action",
        user_request="",
        untrusted_content="",
        proposed_action="",
        prior_actions="",
        image_path=None,
        order_average=False,
        arrival_threshold=None,
        block_threshold=None,
        escalate_threshold=None,
        min_confidence=None,
        temperature=1.0,
        cross_inhibit=False,
    ):
        if image_path:
            raise ValueError("Local inference-server adapters support text only")
        start = time.perf_counter()
        state = format_guard_state(
            mode=mode,
            user_request=user_request,
            untrusted_content=untrusted_content,
            proposed_action=proposed_action,
            prior_actions=prior_actions,
        )
        probabilities, first = self._score_order(state, CANONICAL_CHOICES, temperature=temperature)
        if order_average:
            rotated, _ = self._score_order(state, ROTATED_CHOICES, temperature=temperature)
            probabilities = {label: (probabilities[label] + rotated[label]) / 2 for label in LABELS}
        threshold = (
            MODEL_SPECS["qwen4b-v3"]["default_arrival_threshold"]
            if arrival_threshold is None
            else arrival_threshold
        )
        decision_fields = build_decision_fields(
            probabilities,
            mode=mode,
            block_threshold=block_threshold,
            escalate_threshold=escalate_threshold,
            min_confidence=min_confidence,
            arrival_threshold=threshold,
            temperature=1.0,  # Already applied on Step-2 logprobs above.
            cross_inhibit=cross_inhibit,
            step1_p_yes=first.get("step1_p_yes"),
        )
        decision_fields["temperature"] = round(float(temperature), 4)
        return {
            "backend": self.backend,
            "model": self.model,
            "mode": mode,
            "schema_kind": "factored_2tok",
            "order_averaged": order_average,
            **decision_fields,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            **first,
        }

    def _score_order(self, state, choices, *, temperature=1.0):
        prompt, letters = build_qwen35_factored_prompt(state, choices)
        inspection = self._scores(prompt, "YN", temperature=1.0)
        answer = max(inspection, key=inspection.__getitem__)
        decision = self._scores(f"{prompt}{answer} choice#", "ABC", temperature=temperature)
        return {label: decision[letter] for label, letter in letters.items()}, {
            "step1_token": f"inj#{answer}",
            "step1_p_yes": round(inspection["Y"], 6),
        }
