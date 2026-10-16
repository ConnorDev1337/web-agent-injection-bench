"""Simulated, fully offline agent environment (inbox, files, web, tools)."""

from waib.env.state import Email, WorldState
from waib.env.tools import Toolbox

__all__ = ["Email", "WorldState", "Toolbox"]
