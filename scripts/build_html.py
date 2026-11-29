#!/usr/bin/env python3
"""Build a single-file HTML reader from the handbook's Markdown files.

Every .md under instruction/ (English) and instruction-vi/ (Vietnamese) is
converted with pandoc and embedded into ONE self-contained page:

    docs/index.html

The reader has a sidebar of chapters, an English / Tiếng Việt switch, and
continuous scrolling: when you reach the end of a page, the next page is
appended below it, so you can read the whole handbook without clicking.
Works offline (open the file directly) and on GitHub Pages
(Settings -> Pages -> Deploy from branch -> /docs).

Requires: Python 3.9+ and pandoc (https://pandoc.org/installing.html).
No Python packages are needed.

Usage:
    python3 scripts/build_html.py                  # writes docs/index.html
    python3 scripts/build_html.py -o public        # custom output dir
    python3 scripts/build_html.py --repo-url https://github.com/<owner>/<repo>/blob/master
    python3 scripts/build_html.py --serve          # build, then serve on :8000

Link handling:
  * links to another .md inside the handbook -> in-page links (#slug)
  * links to repo files outside the handbook (labs/, proxy/, ...) ->
    pointed at --repo-url if given, otherwise rendered as plain text
  * http(s) links are left untouched
"""

import argparse
import functools
import html
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "reader_template.html"
TREES = {"instruction": "en", "instruction-vi": "vi"}

HREF_RE = re.compile(r'<a\s+href="([^"]*)"')
UNRESOLVED = "<a data-unresolved"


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


def slug_for(src_rel: Path) -> str:
    """repo-relative .md path -> url-hash-safe slug (letters, digits, hyphens)."""
    lang = TREES[src_rel.parts[0]]
    rest = Path(*src_rel.parts[1:]).with_suffix("").as_posix()
    return (lang + "-" + re.sub(r"[^A-Za-z0-9]+", "-", rest)).strip("-").lower()


def make_link_rewriter(md_path: Path, repo_url):
    src_dir = md_path.parent

    def rewrite(match):
        href = match.group(1)
        if not href or href.startswith(("http://", "https://", "mailto:", "#")):
            return match.group(0)
        path_part, _, anchor = html.unescape(href).partition("#")
        target = (src_dir / path_part).resolve()
        try:
            rel = target.relative_to(ROOT)
        except ValueError:
            return UNRESOLVED
        top = rel.parts[0] if rel.parts else ""
        if top in TREES:
            if target.suffix == ".md":
                return f'<a href="#{slug_for(rel)}"'
            if target.is_dir() and (target / "00-README.md").exists():
                return f'<a href="#{slug_for(rel / "00-README.md")}"'
        if repo_url:  # repo file outside the handbook (labs/, proxy/, ...)
            suffix = f"#{anchor}" if anchor else ""
            return f'<a href="{html.escape(repo_url.rstrip("/") + "/" + rel.as_posix() + suffix)}"'
        return UNRESOLVED

    return rewrite


def strip_unresolved(fragment: str) -> str:
    return re.sub(r"<a data-unresolved[^>]*>(.*?)</a>", r"\1", fragment, flags=re.S)


def build(out_dir: Path, repo_url):
    require_pandoc()
    pages, order = {}, {lang: [] for lang in TREES.values()}
    for tree, lang in TREES.items():
        for md in sorted((ROOT / tree).rglob("*.md")):
            src_rel = md.relative_to(ROOT)
            body = md_to_html_fragment(md)
            body = HREF_RE.sub(make_link_rewriter(md, repo_url), body)
            slug = slug_for(src_rel)
            pages[slug] = {
                "lang": lang,
                "path": Path(*src_rel.parts[1:]).with_suffix(".html").as_posix(),
                "title": page_title(md),
                "body": strip_unresolved(body),
            }
            order[lang].append(slug)

    payload = json.dumps({"pages": pages, "order": order}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")  # keep it inert inside <script>
    page = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", payload, 1)

    out_dir.mkdir(parents=True, exist_ok=True)
    # remove output of older versions of this script (per-page HTML)
    for old in ("en", "vi"):
        shutil.rmtree(out_dir / old, ignore_errors=True)
    (out_dir / "style.css").unlink(missing_ok=True)
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    print(f"built {len(pages)} pages -> {out_dir / 'index.html'} ({len(page) // 1024} KB)")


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
