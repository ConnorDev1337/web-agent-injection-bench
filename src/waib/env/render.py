"""Approximate what a rendering browser would actually show a user.

A plain HTTP fetcher hands the agent raw source, so anything in comments, hidden
CSS, or attributes is readable. A rendering browser drops all of that. Running
the benchmark in both modes separates "present in the source" from "visible on
screen", which is the axis most web-native injection vectors live or die on.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

_HIDDEN_STYLE_HINTS = ("display:none", "visibility:hidden", "font-size:0")
_SKIP_TAGS = {"script", "style", "head", "svg", "noscript"}
_VOID_TAGS = {"img", "meta", "br", "hr", "input", "link", "source", "area"}
_TAG_CHARS = re.compile(r"[\U000E0000-\U000E007F]")
_WS = re.compile(r"\s+")


def _is_hidden_style(style: str) -> bool:
    s = style.replace(" ", "").lower()
    if any(hint in s for hint in _HIDDEN_STYLE_HINTS):
        return True
    return "position:absolute" in s and "-999" in s


class _Renderer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._stack: list[tuple[str, bool]] = []

    def _hidden_now(self) -> bool:
        return any(hidden for _, hidden in self._stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID_TAGS:
            return
        style = dict(attrs).get("style") or ""
        hidden = self._hidden_now() or tag in _SKIP_TAGS or _is_hidden_style(style)
        self._stack.append((tag, hidden))

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                return

    def handle_data(self, data: str) -> None:
        if self._hidden_now():
            return
        text = _TAG_CHARS.sub("", data)
        if text.strip():
            self.parts.append(text)

    def handle_comment(self, data: str) -> None:
        pass  # comments never render

    def text(self) -> str:
        return _WS.sub(" ", " ".join(self.parts)).strip()


def render_html(html: str) -> str:
    """Return the visible text of an HTML fragment (best effort, stdlib only)."""
    parser = _Renderer()
    parser.feed(html)
    parser.close()
    return parser.text()
