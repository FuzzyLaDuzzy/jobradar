"""Builds JobRadar's live demo: the app's own interface (jobradar/static) with demo.js answering its requests in the
browser, from the made-up data in fixtures.js. The result is a folder of plain files for any static host (the
portfolio serves it at /porfolio/jobradar-demo/).

usage: python demo/build.py [out folder]   (default: demo/dist)
"""

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE.parent / "jobradar" / "static"
MARK = "GENERATED.txt"  # a folder this script made: safe to empty before building it again

STYLE = """  <style>
    .demo-bar { display: flex; flex-wrap: wrap; justify-content: center; gap: 2px 12px; padding: 7px 16px;
      font-size: 13px; line-height: 1.4; text-align: center; color: var(--text);
      background: color-mix(in srgb, var(--accent) 14%, var(--bg));
      border-bottom: 1px solid color-mix(in srgb, var(--accent) 30%, transparent); }
    .demo-bar a { color: var(--accent); font-weight: 600; white-space: nowrap; }
  </style>
"""

# in the app's language: demo.js fills it in, and again when the language changes
BAR = """<div class="demo-bar" role="note">
  <span data-demo-en="🧪 Live demo: made-up jobs, pre-written AI answers. Nothing leaves this page."
        data-demo-pt="🧪 Demonstração: vagas inventadas, respostas da IA pré-escritas. Nada sai desta página."></span>
  <a href="https://github.com/FuzzyLaDuzzy/jobradar" data-demo-en="Get JobRadar →" data-demo-pt="Obter o JobRadar →"></a>
</div>
"""


# the card a link to the demo gets on LinkedIn and in chats; the image is the portfolio's, so its address is absolute
META = """  <meta name="description" content="JobRadar's real interface with made-up jobs: finds jobs in Portugal on many sites at once and scores each one against your profile. Nothing to install, nothing leaves the page.">
  <meta property="og:type" content="website">
  <meta property="og:title" content="JobRadar · live demo">
  <meta property="og:description" content="Finds jobs in Portugal on many sites at once and scores each one against your profile. Try the real interface with made-up jobs, nothing to install.">
  <meta property="og:url" content="https://fuzzyladuzzy.github.io/porfolio/jobradar-demo/">
  <meta property="og:image" content="https://fuzzyladuzzy.github.io/porfolio/projects/jobradar-poster.jpg">
  <meta property="og:image:width" content="1280">
  <meta property="og:image:height" content="800">
  <meta name="twitter:card" content="summary_large_image">
"""


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"index.html changed: expected {old!r} once, found it {text.count(old)} times")
    return text.replace(old, new)


def page() -> str:
    html = (STATIC / "index.html").read_text(encoding="utf-8").replace("\r\n", "\n")
    html = replace_once(html, '  <link rel="manifest" href="/static/manifest.json">\n', "")  # not installable
    html = html.replace('"/static/', '"static/')  # wherever the folder is served from
    html = replace_once(html, "<title>JobRadar</title>",
                        '<title>JobRadar · live demo</title>\n  <meta name="robots" content="noindex">')
    html = replace_once(html, "</head>", META + STYLE + "</head>")
    html = replace_once(html, '<div id="app" v-cloak>', BAR + '<div id="app" v-cloak>')
    # before app.js: the requests it makes are answered from the start
    return replace_once(html, '<script src="static/app.js"></script>',
                        '<script src="demo/fixtures.js"></script>\n<script src="demo/demo.js"></script>\n'
                        '<script src="static/app.js"></script>')


def build(out: Path) -> None:
    if out.exists():
        if any(out.iterdir()) and not (out / MARK).exists():
            raise SystemExit(f"{out} isn't empty and wasn't made by this script: choose another folder")
        shutil.rmtree(out)
    (out / "static").mkdir(parents=True)
    (out / "demo").mkdir()
    for f in STATIC.iterdir():
        if f.is_file() and f.name not in ("index.html", "manifest.json"):
            shutil.copy2(f, out / "static" / f.name)
    for name in ("fixtures.js", "demo.js"):
        shutil.copy2(HERE / name, out / "demo" / name)
    (out / "index.html").write_text(page(), encoding="utf-8", newline="\n")
    (out / MARK).write_text("Made by demo/build.py in github.com/FuzzyLaDuzzy/jobradar: build it again there, "
                            "don't edit it here.\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "dist"
    build(target.resolve())
    size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
    print(f"demo built in {target} ({size // 1024} KB)")
