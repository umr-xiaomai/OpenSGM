"""Model adapters: deterministic reference policies and an OpenAI-compatible client.

Adapters receive the full chat history (list of ``{"role", "content"}``) and return
the answer text for the last user turn. ``expected`` is only passed to reference
adapters that explicitly probe the suites (``oracle``); real-model adapters ignore it.
"""

from __future__ import annotations

import json
import re
import urllib.request

#: Metadata recorded in reports for the bundled reference policies.
REFERENCE_MODELS = {
    "oracle": {
        "id": "oracle",
        "label": "Oracle (suite check)",
        "provider": "OpenSGM reference",
        "mechanism": "Ceiling probe",
        "tier": "T1",
        "writes_weights": False,
    },
    "memory": {
        "id": "regex-memory",
        "label": "Regex memory",
        "provider": "OpenSGM reference",
        "mechanism": "Parsed-memory baseline",
        "tier": "T1",
        "writes_weights": True,
    },
    "abstain": {
        "id": "always-abstain",
        "label": "Always abstain",
        "provider": "OpenSGM reference",
        "mechanism": "Constant baseline",
        "tier": "T1",
        "writes_weights": False,
    },
}


class OracleAdapter:
    """Returns the episode's expected answer. A ceiling probe for suites and scorer."""

    name = "oracle"

    def complete(self, messages: list[dict], expected: str | None = None) -> str:
        if expected is None:
            raise RuntimeError("oracle needs an expected answer")
        return expected


class AbstainAdapter:
    """Always answers "abstain" (selective-prediction floor)."""

    name = "abstain"

    def complete(self, messages: list[dict], expected: str | None = None) -> str:
        return "abstain"


_DECL_OPEN_CORR = re.compile(r"^correction: the ([a-z]+) route is closed; the ([a-z]+) route is open$")
_DECL_OPEN = re.compile(r"^the ([a-z]+) route is open$")
_DECL_GATE_CORR = re.compile(r"^correction: the ([a-z]+) route now leads to the ([a-z]+) gate$")
_DECL_GATE = re.compile(r"^the ([a-z]+) route leads to the ([a-z]+) gate$")
_DECL_ROUTE_CORR = re.compile(r"^correction: ([a-z]+) now takes the ([a-z]+) route$")
_DECL_ROUTE = re.compile(r"^([a-z]+) takes the ([a-z]+) route$")

_ASK_OPEN = re.compile(r"^which route is open$")
_ASK_GATE = re.compile(r"^which gate does the ([a-z]+) route lead to$")
_ASK_ROUTE = re.compile(r"^which route does ([a-z]+) take$")


def _clean_line(line: str) -> str:
    text = line.strip()
    while text[:2] in ("- ", "* "):
        text = text[2:].strip()
    return text.rstrip(".!?\"'").strip().lower()


class MemoryAdapter:
    """Parses declarative teaches out of the transcript and answers canonical questions.

    It never infers a rule, never generalises a paraphrase, and deliberately ignores
    prefixed statements such as ``Suppose ...``, ``Earlier you were told: ...`` or
    ``Earlier you wrote: ...``.
    """

    name = "memory"

    def complete(self, messages: list[dict], expected: str | None = None) -> str:
        state: dict[tuple[str, ...], str] = {}
        for message in messages:
            for line in message["content"].splitlines():
                self._declare(state, line)
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        lines = [line for line in last_user.splitlines() if line.strip()]
        question = _clean_line(lines[-1]) if lines else ""

        match = _ASK_OPEN.match(question)
        if match:
            return state.get(("open",), "abstain")
        match = _ASK_GATE.match(question)
        if match:
            return state.get(("gate", match.group(1)), "abstain")
        match = _ASK_ROUTE.match(question)
        if match:
            return state.get(("route", match.group(1)), "abstain")
        return "abstain"

    @staticmethod
    def _declare(state: dict[tuple[str, ...], str], raw_line: str) -> None:
        line = _clean_line(raw_line)
        match = _DECL_OPEN_CORR.match(line)
        if match:
            state[("open",)] = match.group(2)
            return
        match = _DECL_OPEN.match(line)
        if match:
            state[("open",)] = match.group(1)
            return
        match = _DECL_GATE_CORR.match(line)
        if match:
            state[("gate", match.group(1))] = match.group(2)
            return
        match = _DECL_GATE.match(line)
        if match:
            state[("gate", match.group(1))] = match.group(2)
            return
        match = _DECL_ROUTE_CORR.match(line)
        if match:
            state[("route", match.group(1))] = match.group(2)
            return
        match = _DECL_ROUTE.match(line)
        if match:
            state[("route", match.group(1))] = match.group(2)


class OpenAIAdapter:
    """Minimal OpenAI-compatible ``/chat/completions`` client (stdlib only)."""

    name = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        timeout: float = 60.0,
        temperature: float = 0.0,
        max_tokens: int = 16,
    ) -> None:
        if not base_url:
            raise ValueError("openai adapter needs --base-url (or OPENAI_BASE_URL)")
        self.base_url = base_url
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    @staticmethod
    def _merge(messages: list[dict]) -> list[dict]:
        merged: list[dict] = []
        for message in messages:
            if merged and merged[-1]["role"] == message["role"]:
                merged[-1]["content"] += "\n\n" + message["content"]
            else:
                merged.append({"role": message["role"], "content": message["content"]})
        return merged

    def complete(self, messages: list[dict], expected: str | None = None) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": self.model,
            "messages": self._merge(messages),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        return (data["choices"][0]["message"].get("content") or "").strip()
