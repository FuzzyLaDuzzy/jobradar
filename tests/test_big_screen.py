"""The big screen: the list and the open job side by side, and everything larger (style.css, app.js WIDE)."""

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "jobradar" / "static"
CSS = (STATIC / "style.css").read_text(encoding="utf-8")
APP_JS = (STATIC / "app.js").read_text(encoding="utf-8")


def test_the_page_and_the_styles_agree_on_what_is_wide():
    wide = re.search(r'const WIDE = "([^"]+)"', APP_JS).group(1)
    assert f"@media {wide} {{ :root {{ --app:" in CSS


def test_heights_measured_on_the_window_follow_the_zoom():
    # inside `zoom: 1.25`, 100vh is 125% of the window: a window or panel measured with it would leave the screen
    rules = re.sub(r"/\*.*?\*/", "", CSS, flags=re.S)
    assert re.findall(r"100v[hw](?! / var\(--zoom\))", rules) == ["100vw"]  # --app, which min() caps before any zoom
