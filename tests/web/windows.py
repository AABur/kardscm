"""Shared check for the windows of the webUI."""

from __future__ import annotations

import re


def assert_window(html: str) -> None:
    """Check the frame that all windows share: title and labelled close button."""
    assert re.search(r'<div class="window[ "]', html)
    assert re.search(r'<h2 id="window-title">\s*[^<\s]', html)
    assert re.search(r'<button[^>]* data-close aria-label="close"', html)
