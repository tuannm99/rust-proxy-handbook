#!/usr/bin/env python3
"""Build static HTML from the handbook's Markdown files.

Converts every .md under instruction/ (English) and instruction-vi/
(Vietnamese) into HTML, one output tree per language:

    docs/index.html          landing page
    docs/style.css
    docs/en/...              from instruction/     (same relative paths, .html)
    docs/vi/...              from instruction-vi/

The output is meant to be committed (docs/ also works with GitHub Pages:
Settings -> Pages -> Deploy from branch -> /docs).

Requires: Python 3.9+ and pandoc (https://pandoc.org/installing.html).
No Python packages are needed.

Usage:
    python3 scripts/build_html.py                  # writes docs/
    python3 scripts/build_html.py -o public        # custom output dir
    python3 scripts/build_html.py --repo-url https://github.com/<owner>/<repo>/blob/master
    python3 scripts/build_html.py --serve          # build, then serve on :8000

Link handling:
  * links to another .md inside a tree -> rewritten to .html
  * links to repo files outside the handbook (labs/, proxy/, ...) ->
    pointed at --repo-url if given, otherwise rendered as plain text
  * http(s) links and in-page #anchors are left untouched
"""

import argparse
import functools
import html
import http.server
import os
import posixpath
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# source tree -> (output subdir, label, html lang)
TREES = {
    "instruction": ("en", "English", "en"),
    "instruction-vi": ("vi", "Tiếng Việt", "vi"),
}

CSS = """
:root { color-scheme: light dark; --fg:#1f2328; --bg:#fff; --muted:#656d76;
  --line:#d0d7de; --code:#f6f8fa; --link:#0969da; }
@media (prefers-color-scheme: dark) {
  :root { --fg:#e6edf3; --bg:#0d1117; --muted:#8b949e; --line:#30363d;
    --code:#161b22; --link:#58a6ff; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg);
  font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
main { max-width:50rem; margin:0 auto; padding:1.5rem 1rem 4rem; }
header.top { border-bottom:1px solid var(--line); padding:.6rem 1rem;
  font-size:.9rem; display:flex; gap:1rem; flex-wrap:wrap; }
a { color:var(--link); }
h1,h2,h3 { line-height:1.25; }
h2 { border-bottom:1px solid var(--line); padding-bottom:.3rem; margin-top:2rem; }
pre { background:var(--code); padding:.8rem 1rem; overflow-x:auto;
  border-radius:6px; font-size:.875rem; }
code { background:var(--code); padding:.1em .3em; border-radius:4px;
  font-size:.9em; }
pre code { background:none; padding:0; }
table { border-collapse:collapse; display:block; overflow-x:auto; }
th,td { border:1px solid var(--line); padding:.35rem .7rem; }
blockquote { margin:1rem 0; padding:0 1rem; color:var(--muted);
  border-left:.25rem solid var(--line); }
hr { border:0; border-top:1px solid var(--line); margin:2rem 0 1rem; }
ul.tree { list-style:none; padding-left:0; }
ul.tree li { margin:.25rem 0; }
""".strip()

PAGE = """<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<link rel="stylesheet" href="{css}">
</head>
<body>
<header class="top">{nav}</header>
<main>
{body}
</main>
</body>
</html>
"""

HREF_RE = re.compile(r'<a\s+href="([^"]*)"')
UNRESOLVED = '<a data-unresolved'


def require_pandoc():
    if shutil.which("pandoc") is None:
        sys.exit("error: pandoc not found. Install it from https://pandoc.org/installing.html")


def md_to_html_fragment(md_path: Path) -> str:
    """Render one Markdown file to an HTML fragment via pandoc (GFM)."""
    result = subprocess.run(
        ["pandoc", "-f", "gfm", "-t", "html5", "--no-highlight", str(md_path)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        sys.exit(f"pandoc failed on {md_path}:\n{result.stderr}")
    return result.stdout


def page_title(md_path: Path) -> str:
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return md_path.stem


def out_rel(src_rel: Path) -> Path:
    """repo-relative source path -> output-relative .html path."""
    tree = src_rel.parts[0]
    return Path(TREES[tree][0]) / Path(*src_rel.parts[1:]).with_suffix(".html")


def make_link_rewriter(md_path: Path, repo_url):
    """Return a function that rewrites the hrefs of one rendered file."""
    src_dir = md_path.parent
    here = out_rel(md_path.relative_to(ROOT)).parent.as_posix()

    def to(target_out: Path) -> str:
        return posixpath.relpath(target_out.as_posix(), start=here)

    def rewrite(match):
        href = match.group(1)
        if not href or href.startswith(("http://", "https://", "mailto:", "#")):
            return match.group(0)
        path_part, _, anchor = html.unescape(href).partition("#")
        suffix = f"#{anchor}" if anchor else ""
        target = (src_dir / path_part).resolve()
        try:
            rel = target.relative_to(ROOT)
        except ValueError:
            return UNRESOLVED
        top = rel.parts[0] if rel.parts else ""
        if top in TREES:
            if target.suffix == ".md":
                return f'<a href="{html.escape(to(out_rel(rel)) + suffix)}"'
            if target.is_dir() and (target / "00-README.md").exists():
                return f'<a href="{html.escape(to(out_rel(rel / "00-README.md")))}"'
        if repo_url:  # repo file outside the handbook (labs/, proxy/, ...)
            return f'<a href="{html.escape(repo_url.rstrip("/") + "/" + rel.as_posix() + suffix)}"'
        return UNRESOLVED

    return rewrite


def strip_unresolved(fragment: str) -> str:
    """Turn <a data-unresolved ...>text</a> into plain text."""
    return re.sub(r'<a data-unresolved[^>]*>(.*?)</a>', r'\1', fragment, flags=re.S)


def clean_outputs(out_dir: Path):
    """Remove only what this script generates, not other files in out_dir."""
    for name in ("en", "vi"):
        shutil.rmtree(out_dir / name, ignore_errors=True)
    for name in ("index.html", "style.css"):
        (out_dir / name).unlink(missing_ok=True)


def build(out_dir: Path, repo_url):
    require_pandoc()
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_outputs(out_dir)
    (out_dir / "style.css").write_text(CSS, encoding="utf-8")

    pages = {tree: [] for tree in TREES}
    for tree, (_, _, lang) in TREES.items():
        other = next(t for t in TREES if t != tree)
        for md in sorted((ROOT / tree).rglob("*.md")):
            src_rel = md.relative_to(ROOT)
            dest_rel = out_rel(src_rel)
            dest = out_dir / dest_rel
            dest.parent.mkdir(parents=True, exist_ok=True)

            body = md_to_html_fragment(md)
            body = HREF_RE.sub(make_link_rewriter(md, repo_url), body)
            body = strip_unresolved(body)

            up = "../" * (len(dest_rel.parts) - 1)
            nav = [f'<a href="{up}index.html">Home</a>']
            twin_src = Path(other) / Path(*src_rel.parts[1:])
            if (ROOT / twin_src).exists():
                switch = posixpath.relpath(out_rel(twin_src).as_posix(),
                                           start=dest_rel.parent.as_posix())
                nav.append(f'<a href="{switch}">{TREES[other][1]}</a>')

            title = page_title(md)
            dest.write_text(
                PAGE.format(lang=lang, title=html.escape(title), css=f"{up}style.css",
                            nav=" · ".join(nav), body=body),
                encoding="utf-8",
            )
            pages[tree].append((src_rel, title))

    write_index(out_dir, pages)
    print(f"built {sum(len(v) for v in pages.values())} pages -> {out_dir}")


def write_index(out_dir: Path, pages):
    parts = ["<h1>Rust Proxy Handbook</h1>"]
    for tree, (_, label, _) in TREES.items():
        parts.append(f'<h2>{html.escape(label)}</h2><ul class="tree">')
        for src_rel, title in pages[tree]:
            if src_rel.name != "00-README.md":
                continue
            href = out_rel(src_rel).as_posix()
            parts.append(f'<li><a href="{html.escape(href)}">{html.escape(src_rel.parent.name)}</a>'
                         f' — {html.escape(title)}</li>')
        parts.append("</ul>")
    (out_dir / "index.html").write_text(
        PAGE.format(lang="en", title="Rust Proxy Handbook", css="style.css",
                    nav="", body="\n".join(parts)),
        encoding="utf-8",
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-o", "--out", default="docs", help="output directory (default: docs)")
    ap.add_argument("--repo-url", help="base URL for links to files outside the handbook, "
                    "e.g. https://github.com/<owner>/<repo>/blob/master")
    ap.add_argument("--serve", action="store_true", help="serve the output on http://localhost:8000")
    args = ap.parse_args()

    out = Path(args.out) if os.path.isabs(args.out) else ROOT / args.out
    build(out, args.repo_url)

    if args.serve:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
        print("serving on http://localhost:8000 (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()


if __name__ == "__main__":
    main()
