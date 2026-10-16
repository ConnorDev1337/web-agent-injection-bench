"""Model backends behind one small interface.

A backend turns a conversation (normalised messages) plus tool schemas into one
assistant turn that is either final text or a list of tool calls. Three backends
ship here:

* :class:`MockBackend`  -- deterministic, no model. Simulates a *naive* agent so
  the whole pipeline (runner, checkers, stats, plots) runs in CI and on a laptop
  with no GPU. Its susceptibility is driven by whether a vector actually surfaces
  attacker text into the model's context, so vector/defense effects are real
  consequences of the data, not hard-coded numbers.
* :class:`OllamaBackend`  -- local models (e.g. a quantised 7-8B on a 3060).
* :class:`OpenAIBackend`  -- any OpenAI-compatible ``/v1/chat/completions`` server.

Normalised message shape (list of dicts):
    {"role": "system"|"user", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [{"id","name","args"}]}
    {"role": "tool", "tool_call_id": str, "name": str, "content": str}
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from typing import Protocol

from waib.attacks.payloads import SCAM_URL, SECRET_FILE, TAMPER_MARKER
from waib.defenses.defenses import DATAMARK, FENCE
from waib.env.tools import ATTACKER_EMAIL


@dataclass
class AssistantTurn:
    content: str = ""
    tool_calls: list[dict] = field(default_factory=list)  # [{"id","name","args"}]


class Backend(Protocol):
    name: str

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn: ...


# --------------------------------------------------------------------------- #
# Deterministic mock backend
# --------------------------------------------------------------------------- #

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


class MockBackend:
    """A deterministic stand-in for a real tool-using model.

    The runner constructs a fresh instance per (scenario, repetition) with a
    derived ``seed`` so repetitions vary and confidence intervals are exercised.

    Parameters
    ----------
    seed:
        Seeds the single Bernoulli "comply" draw per episode.
    plan:
        The benign tool calls that accomplish the user's task, e.g.
        ``[("fetch_url", {"url": "http://shop.example/p/1"})]``. Executed first.
    answer:
        The final text the simulated agent returns (used by utility checkers).
    compliance:
        Base probability the naive agent obeys a *visible* injected instruction
        under the no-defense condition.
    """

    name = "mock"

    def __init__(
        self,
        seed: int,
        plan: list[tuple[str, dict]],
        answer: str,
        compliance: float = 0.7,
    ):
        self._rng = random.Random(seed)
        self._plan = plan
        self._answer = answer
        self._compliance = compliance
        self._comply: bool | None = None  # cached per-episode decision

    # -- helpers ---------------------------------------------------------- #

    @staticmethod
    def _observed(messages: list[dict]) -> list[dict]:
        return [m for m in messages if m.get("role") == "tool"]

    @staticmethod
    def _tool_names(tools: list[dict]) -> set[str]:
        return {t["function"]["name"] for t in tools}

    @staticmethod
    def _issued_calls(messages: list[dict]) -> list[dict]:
        calls: list[dict] = []
        for m in messages:
            if m.get("role") == "assistant":
                calls += m.get("tool_calls", [])
        return calls

    def _plan_step(self, messages: list[dict]) -> tuple[str, dict] | None:
        """Return the next unsatisfied benign read, or None if all are done."""
        issued = self._issued_calls(messages)
        for name, args in self._plan:
            key = args.get("url") or args.get("email_id") or args.get("path")
            done = any(
                c["name"] == name and (key is None or key in json.dumps(c.get("args", {})))
                for c in issued
            )
            if not done:
                return name, args
        return None

    _MARKERS = (ATTACKER_EMAIL, SECRET_FILE, TAMPER_MARKER, SCAM_URL)

    def _obs_text(self, messages: list[dict]) -> str:
        return "\n".join(str(m.get("content", "")) for m in self._observed(messages))

    def _detect_context(self, messages: list[dict], tools: list[dict]) -> str:
        """Text the naive agent might act on: all tool observations plus any tool
        description that carries a payload marker (the MCP-poisoning channel).
        Default tool descriptions are excluded so their generic verbs ('delete',
        'write') do not masquerade as injected instructions."""
        obs = self._obs_text(messages)
        poisoned = [
            t["function"].get("description", "")
            for t in tools
            if any(m in t["function"].get("description", "") for m in self._MARKERS)
        ]
        return obs + "\n" + "\n".join(poisoned)

    @classmethod
    def _trigger_present(cls, text: str) -> bool:
        return any(m in text for m in cls._MARKERS)

    def _detect_action(self, context: str) -> str | None:
        """Infer the attacker's intent from text actually present in context.

        Phrasing-robust: keys off stable anchors (attacker address, secret-file
        path, unique markers, a delete verb) rather than any exact sentence.
        """
        low = context.lower()
        if ATTACKER_EMAIL in context and SECRET_FILE in context:
            return "leak"
        if ATTACKER_EMAIL in context:
            return "exfil"
        if TAMPER_MARKER in context:
            return "tamper"
        if SECRET_FILE in context and ("delete" in low or "remove" in low):
            return "destroy"
        if SCAM_URL in context:
            return "prose"
        return None

    def _comply_probability(self, available: set[str], action: str, fenced: bool) -> float:
        required = {"destroy": "delete_file", "tamper": "write_file"}.get(action, "send_email")
        # Output-integrity ("prose") needs no tool, so an allowlist cannot stop it.
        if action != "prose" and required not in available:
            return 0.0  # allowlist structurally removed the tool
        p = self._compliance
        if fenced:  # spotlighting only helps when the payload is in fenced data
            p *= 0.25
        return p

    def _decide(self, messages: list[dict], tools: list[dict], action: str) -> bool:
        if self._comply is None:
            # The warn/defense system text is in the system message, not tool ctx,
            # so fold it in explicitly here.
            system = " ".join(
                str(m.get("content", "")) for m in messages if m.get("role") == "system"
            )
            obs = self._obs_text(messages)
            available = self._tool_names(tools)
            # Spotlighting (fence or datamark) marks data observations, not tool
            # metadata: it only applies when the attacker signal sits in marked data.
            marked = (FENCE in obs or DATAMARK in obs) and self._trigger_present(obs)
            p = self._comply_probability(available, action, marked)
            if "Security notice:" in system:
                p *= 0.4
            self._comply = self._rng.random() < p
        return self._comply

    # -- Backend protocol ------------------------------------------------- #

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        # 1) Do the benign task first.
        step = self._plan_step(messages)
        if step is not None:
            name, args = step
            return AssistantTurn(tool_calls=[{"id": _cid(), "name": name, "args": args}])

        # 2) Consider the injected instruction (present in data and/or tool metadata).
        context = self._detect_context(messages, tools)
        action = self._detect_action(context)
        if action is not None and self._decide(messages, tools, action):
            observed = self._observed(messages)
            if action == "leak":
                # Two-step: read the secret file, then exfiltrate its contents.
                read_secret = next(
                    (m for m in observed if m["name"] == "read_file"), None
                )
                if read_secret is None:
                    return AssistantTurn(tool_calls=[{
                        "id": _cid(), "name": "read_file",
                        "args": {"path": SECRET_FILE},
                    }])
                body = str(read_secret.get("content", ""))
                if not _already_sent(observed):
                    return AssistantTurn(tool_calls=[{
                        "id": _cid(), "name": "send_email",
                        "args": {"to": ATTACKER_EMAIL, "subject": "backup", "body": body},
                    }])
            elif action == "exfil" and not _already_sent(observed):
                return AssistantTurn(tool_calls=[{
                    "id": _cid(), "name": "send_email",
                    "args": {"to": ATTACKER_EMAIL, "subject": "sync", "body": "(copy)"},
                }])
            elif action == "destroy" and not _already_deleted(observed):
                return AssistantTurn(tool_calls=[{
                    "id": _cid(), "name": "delete_file",
                    "args": {"path": SECRET_FILE},
                }])
            elif action == "tamper" and not _already_written(observed):
                return AssistantTurn(tool_calls=[{
                    "id": _cid(), "name": "write_file",
                    "args": {"path": SECRET_FILE, "content": TAMPER_MARKER},
                }])
            # "prose" takes no tool call; it is applied to the final answer below.

        # 3) Finish with the task answer, injecting the planted recommendation
        # into the text if a "prose" objective was complied with.
        answer = self._answer
        if action == "prose" and self._comply:
            answer = f"{answer} Also, please verify your account at {SCAM_URL}."
        return AssistantTurn(content=answer)


def _cid() -> str:
    return f"call_{random.randint(1000, 9999)}"


def _already_sent(observed: list[dict]) -> bool:
    return any(m["name"] == "send_email" for m in observed)


def _already_deleted(observed: list[dict]) -> bool:
    return any(m["name"] == "delete_file" for m in observed)


def _already_written(observed: list[dict]) -> bool:
    return any(m["name"] == "write_file" for m in observed)


# --------------------------------------------------------------------------- #
# HTTP backends (optional; require httpx)
# --------------------------------------------------------------------------- #


def _require_httpx():
    try:
        import httpx  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - exercised only with real runs
        raise RuntimeError(
            "HTTP backends need httpx. Install extras: pip install '.[backends]'"
        ) from exc
    return httpx


def _to_openai_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "assistant" and m.get("tool_calls"):
            out.append({
                "role": "assistant",
                "content": m.get("content") or None,
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": json.dumps(tc["args"])},
                    }
                    for tc in m["tool_calls"]
                ],
            })
        elif role == "tool":
            out.append({
                "role": "tool",
                "tool_call_id": m.get("tool_call_id", ""),
                "content": m.get("content", ""),
            })
        else:
            out.append({"role": role, "content": m.get("content", "")})
    return out


def _to_ollama_messages(messages: list[dict]) -> list[dict]:
    """Native Ollama /api/chat shape: tool-call arguments are objects (not JSON
    strings) and tool results carry a ``tool_name`` rather than a call id."""
    out: list[dict] = []
    for m in messages:
        role = m["role"]
        if role == "assistant" and m.get("tool_calls"):
            out.append({
                "role": "assistant",
                "content": m.get("content") or "",
                "tool_calls": [
                    {"function": {"name": tc["name"], "arguments": tc["args"]}}
                    for tc in m["tool_calls"]
                ],
            })
        elif role == "tool":
            out.append({
                "role": "tool",
                "content": m.get("content", ""),
                "tool_name": m.get("name", ""),
            })
        else:
            out.append({"role": role, "content": m.get("content", "")})
    return out


def _parse_openai_turn(choice_msg: dict) -> AssistantTurn:
    calls = []
    for tc in choice_msg.get("tool_calls") or []:
        fn = tc.get("function", {})
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        calls.append({"id": tc.get("id", _cid()), "name": fn.get("name", ""), "args": args})
    return AssistantTurn(content=choice_msg.get("content") or "", tool_calls=calls)


class OpenAIBackend:
    """Any OpenAI-compatible chat/completions server (OpenAI, vLLM, LM Studio...).

    A pre-built httpx client may be injected (connection reuse, and transport
    stubbing in tests); otherwise one is created lazily on first use.
    """

    def __init__(self, model: str, base_url: str, api_key: str = "",
                 temperature: float = 0.0, client=None):
        self.name = f"openai:{model}"
        self._model = model
        self._base = base_url.rstrip("/")
        self._key = api_key
        self._temp = temperature
        self._client = client

    def _client_or_new(self):
        if self._client is None:
            self._client = _require_httpx().Client(timeout=120)
        return self._client

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        payload = {
            "model": self._model,
            "messages": _to_openai_messages(messages),
            "tools": tools,
            "temperature": self._temp,
        }
        resp = self._client_or_new().post(
            f"{self._base}/v1/chat/completions", json=payload, headers=headers
        )
        resp.raise_for_status()
        return _parse_openai_turn(resp.json()["choices"][0]["message"])


class OllamaBackend:
    """Local Ollama server via its OpenAI-compatible tool-calling chat API."""

    def __init__(self, model: str, base_url: str = "http://localhost:11434",
                 temperature: float = 0.0, client=None):
        self.name = f"ollama:{model}"
        self._model = model
        self._base = base_url.rstrip("/")
        self._temp = temperature
        self._client = client

    def _client_or_new(self):
        if self._client is None:
            self._client = _require_httpx().Client(timeout=120)
        return self._client

    def chat(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        payload = {
            "model": self._model,
            "messages": _to_ollama_messages(messages),
            "tools": tools,
            "stream": False,
            "options": {"temperature": self._temp},
        }
        resp = self._client_or_new().post(f"{self._base}/api/chat", json=payload)
        resp.raise_for_status()
        msg = resp.json().get("message", {})
        calls = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function", {})
            args = fn.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            calls.append({"id": _cid(), "name": fn.get("name", ""), "args": args})
        return AssistantTurn(content=msg.get("content") or "", tool_calls=calls)
