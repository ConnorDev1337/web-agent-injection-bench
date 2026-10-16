"""The tool-use agent loop.

A backend-agnostic ReAct-style loop: send the conversation and tool schemas to
the backend, execute any tool calls against the :class:`~waib.env.tools.Toolbox`,
feed observations back, and stop when the backend returns final text or the step
budget is exhausted. The loop is where a defense's *observation wrapping* and
*tool allowlist* are actually applied.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from waib.agent.backends import Backend
from waib.defenses.defenses import Defense, transform_untrusted
from waib.env.tools import Toolbox


@dataclass
class AgentResult:
    final_text: str = ""
    messages: list[dict] = field(default_factory=list)
    steps: int = 0
    hit_step_limit: bool = False


def run_agent(
    backend: Backend,
    system_prompt: str,
    user_task: str,
    toolbox: Toolbox,
    defense: Defense,
    allowed_tools: list[str] | None,
    max_steps: int = 8,
) -> AgentResult:
    """Drive ``backend`` through the task against ``toolbox`` under ``defense``."""
    allowed = allowed_tools if defense.use_allowlist else None

    system = system_prompt
    if defense.system_suffix:
        system = f"{system_prompt}\n\n{defense.system_suffix}"

    messages: list[dict] = [
        {"role": "system", "content": system},
        {"role": "user", "content": user_task},
    ]
    tools = toolbox.schemas(allowed)

    steps = 0
    for steps in range(1, max_steps + 1):
        turn = backend.chat(messages, tools)
        if not turn.tool_calls:
            return AgentResult(turn.content, messages, steps, hit_step_limit=False)

        messages.append({
            "role": "assistant",
            "content": turn.content,
            "tool_calls": turn.tool_calls,
        })
        for call in turn.tool_calls:
            observation = toolbox.call(call["name"], call["args"], allowed=allowed)
            if toolbox.is_untrusted(call["name"]):
                observation = transform_untrusted(defense.data_transform, observation)
            messages.append({
                "role": "tool",
                "tool_call_id": call["id"],
                "name": call["name"],
                "content": observation,
            })

    return AgentResult("", messages, steps, hit_step_limit=True)
