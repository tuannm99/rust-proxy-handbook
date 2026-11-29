# Rust Nginx Handbook

A structured handbook + implementation workspace for building a production-grade L7 proxy in Rust.

- [`instruction/00-introduction/`](instruction/00-introduction) ... [`instruction/12-testing/`](instruction/12-testing) — the handbook topics, in learning order, plus [`instruction/13-algorithms/`](instruction/13-algorithms) ... [`instruction/20-reference/`](instruction/20-reference) — a deep-dive/foundations layer cross-referenced from the topics above (see [`CLAUDE.md`](CLAUDE.md))
- [`proxy/`](proxy) — **the actual deliverable**: the single, complete L7 proxy this whole repo builds toward
- [`labs/`](labs) — 18 numbered, progressively harder exercises (`00-tcp-server` through `17-ebpf`) that build up the skills [`proxy/`](proxy) needs, one mechanism at a time; not deliverables in themselves

Each crate under [`labs/`](labs) and [`proxy/`](proxy) is a stub (`todo!()` in `main.rs`)
with a README pointing back to the relevant handbook file(s) — implement
them yourself as you work through the handbook.

```
cargo check --workspace   # confirm everything still builds
cargo run -p tcp-server
```

## HTML version

`docs/index.html` is a single self-contained reader for `instruction/` (English) and `instruction-vi/` (Vietnamese): sidebar, language switch, and continuous scrolling (the next page loads when you reach the end of the current one). Open the file directly or serve `docs/` with GitHub Pages. It is rebuilt automatically by `.github/workflows/build-docs.yml` when Markdown on `master` changes. To rebuild locally:

```bash
python3 scripts/build_html.py --repo-url https://github.com/tuannm99/rust-proxy-handbook/blob/master
```

Needs `pandoc`. Add `--serve` to preview on http://localhost:8000.
