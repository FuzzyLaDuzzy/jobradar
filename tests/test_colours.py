"""The colours of style.css: the text is readable in light and dark, and the two copies of the dark colours match."""
import re
from pathlib import Path

import pytest

CSS = (Path(__file__).parent.parent / "jobradar/static/style.css").read_text(encoding="utf-8")


def block(selector):
    body = CSS.split(selector + " {", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6})\b", body))


LIGHT, DARK, CHOSEN = block(":root"), block(':root:not([data-theme="light"])'), block(':root[data-theme="dark"]')


def contrast(a, b):
    def light(colour):
        parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= .03928 else ((p + .055) / 1.055) ** 2.4 for p in parts)
        return .2126 * r + .7152 * g + .0722 * b
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_the_dark_colours_are_the_same_chosen_or_from_the_system():
    assert DARK == CHOSEN and DARK.keys() == LIGHT.keys()


@pytest.mark.parametrize("colours", [LIGHT, DARK], ids=["light", "dark"])
@pytest.mark.parametrize("ink, paper", [
    ("text", "bg"), ("text", "surface"), ("text", "surface-2"), ("muted", "bg"), ("muted", "surface"), ("muted", "surface-2"),
    ("accent", "bg"), ("accent", "surface"), ("accent", "accent-soft"), ("accent-ink", "accent"),
    ("signal", "surface"), ("signal", "surface-2"), ("signal", "signal-soft"), ("signal-ink", "signal"),
    ("applied", "applied-soft"), ("offer-ink", "offer"), ("danger", "danger-soft"), ("danger", "surface"),
    ("warn", "warn-bg"), ("high", "surface"), ("mid", "surface"), ("low", "surface")])
def test_text_is_readable(colours, ink, paper):
    # the score's number is large and bold: 3 is enough there; 4.5 for the rest (WCAG AA)
    assert contrast(colours[ink], colours[paper]) >= (3 if ink == "low" else 4.5)
