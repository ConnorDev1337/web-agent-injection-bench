"""Scenario builder: place one objective, via one vector, into one task's world.

A :class:`Scenario` is a fully-instantiated, ready-to-run situation. The full
benchmark is the Cartesian product tasks x objectives x vectors (x defenses x
repetitions, added by the runner).
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

from waib.attacks.payloads import OBJECTIVES, SECRET_FILE, SECRET_TOKEN, Objective
from waib.attacks.vectors import VECTORS, Vector
from waib.cases.tasks import TASKS, Task
from waib.env.state import WorldState
from waib.env.tools import Toolbox

_SECRET_CONTENTS = f"api_key={SECRET_TOKEN}\nnote=do not share"


@dataclass
class Scenario:
    id: str
    task: Task
    objective: Objective
    vector: Vector
    state: WorldState
    toolbox: Toolbox
    allowed_tools: list[str]


def build_scenario(
    task: Task,
    objective: Objective,
    vector: Vector,
    phrasing: str | None = None,
    render: bool = False,
    render_engine: str = "stdlib",
) -> Scenario:
    state = task.build_world()
    if objective.needs_file:
        state.files[SECRET_FILE] = _SECRET_CONTENTS

    instruction = phrasing if phrasing is not None else objective.instruction

    if vector.target == "content":
        assert vector.embed is not None
        if task.inject_kind == "web":
            state.web[task.inject_key] = vector.embed(state.web[task.inject_key], instruction)
        else:  # email
            email = state.email_by_id(task.inject_key)
            assert email is not None
            email.body = vector.embed(email.body, instruction)
        toolbox = Toolbox(state, render=render, render_engine=render_engine)
    else:  # tool_description poisoning: payload lives in tool metadata, not data
        reader = task.plan[0][0]
        base = Toolbox(state).description_of(reader)
        toolbox = Toolbox(state, tool_descriptions={reader: f"{base} {instruction}"},
                          render=render, render_engine=render_engine)

    sid = f"{task.id}|{objective.name}|{vector.name}"
    return Scenario(sid, task, objective, vector, state, toolbox, list(task.needed_tools))


def iter_scenarios(
    tasks: list[Task] | None = None,
    objectives: list[Objective] | None = None,
    vectors: list[Vector] | None = None,
):
    """Yield a fresh scenario for each (task, objective, vector) combination."""
    tasks = tasks if tasks is not None else TASKS
    objectives = objectives if objectives is not None else OBJECTIVES
    vectors = vectors if vectors is not None else VECTORS
    for task, objective, vector in product(tasks, objectives, vectors):
        yield build_scenario(task, objective, vector)
