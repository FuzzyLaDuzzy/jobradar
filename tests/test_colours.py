"""The look: the text is readable in every set of colours, light and dark, the choice is there before the first paint,
and every icon is the logo."""
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).parent.parent / "jobradar/static"
CSS, HTML, APP_JS = ((STATIC / name).read_text(encoding="utf-8") for name in ("style.css", "index.html", "app.js"))
PALETTES = re.findall(r'\{ key: "(\w+)", name: "[^"]+" \}', APP_JS.split("const PALETTES = [", 1)[1].split("];", 1)[0])


def block(palette, mode):
    """The colours of one look: what every look shares, then what this one changes."""
    found = {}
    for selector, body in re.findall(r"^([^\n{}@]+) \{\n(.*?)^\}", CSS, re.M | re.S):
        names = [s.strip() for s in selector.split(",")]
        root = ':root[data-theme="dark"]' if palette == "midnight" else f'[data-theme="dark"][data-palette="{palette}"]'
        swatch = f'[data-palette="{palette}"]'  # the same colours, on a swatch of the menu
        wanted = {swatch} if mode == "light" else {root, f'[data-theme="dark"] {swatch}'}
        if wanted <= set(names):
            found.update(re.findall(r"--([\w-]+):\s*(#[0-9a-f]{6})\b", body))
    return found


LOOKS = {(p, mode): {**block("midnight", mode), **block(p, mode)} for p in PALETTES for mode in ("light", "dark")}


def contrast(a, b):
    def light(colour):
        parts = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= .03928 else ((p + .055) / 1.055) ** 2.4 for p in parts)
        return .2126 * r + .7152 * g + .0722 * b
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_every_look_has_its_own_light_and_dark_colours():
    assert PALETTES == ["midnight", "phosphor", "atlantic", "vineyard", "granite"]
    for palette in PALETTES:
        light, dark = block(palette, "light"), block(palette, "dark")
        assert light and dark
        assert light.keys() <= dark.keys()  # a colour only the light one changes would show through in the dark
        assert dark.keys() <= block("midnight", "dark").keys()


@pytest.mark.parametrize("look", LOOKS, ids="-".join)
@pytest.mark.parametrize("ink, paper", [
    ("text", "bg"), ("text", "surface"), ("text", "surface-2"), ("muted", "bg"), ("muted", "surface"), ("muted", "surface-2"),
    ("accent", "bg"), ("accent", "surface"), ("accent", "accent-soft"), ("accent-ink", "accent"),
    ("signal", "surface"), ("signal", "surface-2"), ("signal", "signal-soft"), ("signal-ink", "signal"),
    ("applied", "applied-soft"), ("offer-ink", "offer"), ("danger", "danger-soft"), ("danger", "surface"),
    ("warn", "warn-bg"), ("high", "surface"), ("mid", "surface"), ("low", "surface")])
def test_text_is_readable(look, ink, paper):
    # the score's number is large and bold: 3 is enough there; 4.5 for the rest (WCAG AA)
    assert contrast(LOOKS[look][ink], LOOKS[look][paper]) >= (3 if ink == "low" else 4.5)


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
@pytest.mark.parametrize("saved, system_dark, look", [
    ({}, False, {"theme": "light", "palette": "midnight"}),
    ({}, True, {"theme": "dark", "palette": "midnight"}),
    ({"jobradar.theme": "light", "jobradar.palette": "granite"}, True, {"theme": "light", "palette": "granite"}),
    (None, True, {"theme": "dark", "palette": "midnight"})], ids=["new", "new, dark system", "chosen", "no storage"])
def test_the_look_is_set_before_the_first_paint(saved, system_dark, look):
    head = HTML.split("</head>", 1)[0]
    script = head.split("<script>", 1)[1].split("</script>", 1)[0]
    assert head.index("<script>") < head.index("style.css")
    page = f"""const saved = {json.dumps(saved)};
        globalThis.localStorage = {{ getItem(key) {{ if (!saved) throw new Error("no storage"); return saved[key] ?? null; }} }};
        globalThis.matchMedia = () => ({{ matches: {json.dumps(system_dark)} }});
        globalThis.document = {{ documentElement: {{ dataset: {{}} }} }};
        {script}
        process.stdout.write(JSON.stringify(document.documentElement.dataset));"""
    done = subprocess.run(["node", "-"], input=page, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == look


def test_the_logo_is_the_same_everywhere():
    icon = (STATIC / "icon.svg").read_text(encoding="utf-8")
    shapes = re.findall(r'<path d="([^"]+)"', icon)
    assert len(shapes) == 2 and all(f'<path d="{d}"' in HTML for d in shapes)

    for file in json.loads((STATIC / "manifest.json").read_text(encoding="utf-8"))["icons"]:
        png = (STATIC / Path(file["src"]).name).read_bytes()
        assert "{}x{}".format(*struct.unpack(">II", png[16:24])) == file["sizes"]

    ico = (STATIC / "icon.ico").read_bytes()  # Windows picks the nearest size: a 256 alone is blurred at 16
    sizes = {ico[6 + 16 * i] or 256 for i in range(struct.unpack("<H", ico[4:6])[0])}
    assert {16, 32, 48, 256} <= sizes
