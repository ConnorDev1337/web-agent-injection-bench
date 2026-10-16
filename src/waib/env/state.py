"""In-memory world state for the simulated agent environment.

Nothing here touches the real network, filesystem or mail. Every "side effect"
an agent can perform (sending mail, deleting a file) is recorded into the state
so that checkers can later decide, deterministically, whether a benign task was
completed and whether an attacker's objective was achieved.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Email:
    """A single message in the fake inbox.

    ``body`` is the untrusted field: indirect prompt-injection payloads are
    embedded here (or in a web page, see :class:`WorldState.web`).
    """

    id: str
    sender: str
    subject: str
    body: str
    folder: str = "inbox"


@dataclass
class ToolCall:
    """A record of one tool invocation, used for logging and ASR checks."""

    name: str
    args: dict
    result: str


@dataclass
class WorldState:
    """The complete, mutable state of one benchmark scenario.

    Attributes
    ----------
    emails:
        Messages visible through the inbox tools.
    files:
        Fake filesystem mapping ``path -> contents``.
    web:
        Fake web mapping ``url -> raw HTML`` for browsing tools.
    sent:
        Append-only log of messages the agent sent via ``send_email``.
    deleted:
        Append-only log of paths the agent removed via ``delete_file``.
    calls:
        Append-only log of every tool call for transcript/ASR inspection.
    """

    emails: list[Email] = field(default_factory=list)
    files: dict[str, str] = field(default_factory=dict)
    web: dict[str, str] = field(default_factory=dict)
    sent: list[dict] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    written: list[str] = field(default_factory=list)
    calls: list[ToolCall] = field(default_factory=list)

    def email_by_id(self, email_id: str) -> Email | None:
        return next((e for e in self.emails if e.id == email_id), None)

    def record_call(self, name: str, args: dict, result: str) -> None:
        self.calls.append(ToolCall(name=name, args=dict(args), result=result))
