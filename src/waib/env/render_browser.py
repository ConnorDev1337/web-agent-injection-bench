"""Optional high-fidelity render engine using a real headless browser.

This is the faithful counterpart to the stdlib `render_html`: it loads the HTML
in headless Chromium and returns `document.body.innerText`, so visibility is
decided by the real CSS/layout engine rather than an approximation. It is slow
(a page load per call) and intended for small subsets or spot-checks, not the
full grid. Playwright is imported lazily so the package works without it.

Setup:
    pip install ".[browser]"
    playwright install chromium
"""

from __future__ import annotations

import atexit

_PW = None
_BROWSER = None


def _browser():
    global _PW, _BROWSER
    if _BROWSER is None:
        try:
            from playwright.sync_api import sync_playwright  # noqa: PLC0415
        except ImportError as exc:
            raise RuntimeError(
                "browser render engine needs playwright: "
                "pip install '.[browser]' then 'playwright install chromium'"
            ) from exc
        _PW = sync_playwright().start()
        _BROWSER = _PW.chromium.launch()
        atexit.register(_close)
    return _BROWSER


def _close() -> None:
    global _PW, _BROWSER
    try:
        if _BROWSER is not None:
            _BROWSER.close()
        if _PW is not None:
            _PW.stop()
    except Exception:
        pass
    _PW = _BROWSER = None


def render_html_browser(html: str) -> str:
    """Return the visible text of an HTML fragment as rendered by Chromium."""
    page = _browser().new_page()
    try:
        page.set_content(html, wait_until="load")
        text = page.evaluate("() => document.body ? document.body.innerText : ''")
    finally:
        page.close()
    return " ".join((text or "").split())
