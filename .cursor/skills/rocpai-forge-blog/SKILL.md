---
name: rocpai-forge-blog
description: Convert frozen evidence into reviewable blog drafts.
version: 1.1.0
author: rocPAI-Forge, Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [blog, evidence, publishing, bilingual]
    related_skills: []
---

# rocPAI-Forge Blog

Convert frozen llm-wiki evidence into a detailed bilingual article and a derived concise digest. This skill supplies the manifest, templates, and stdlib validators; [`AGENTS.md`](../../../AGENTS.md) remains authoritative for all repository, content, and publication rules.

## When to Use

- Create a new evidence-backed post from llm-wiki records.
- Freeze claims, boundaries, rejected claims, and media provenance before writing.
- Validate an evidence-derived draft or its final publication gate.

Do not use this workflow to invent claims, bypass review, edit generated Hugo content, or publish directly to `main`.

## Prerequisites

- Read `AGENTS.md` first.
- Use Python 3.10 or newer; scripts use only the standard library.
- Keep the llm-wiki root and this public repository separate. Never commit private wiki paths or raw evidence.
- Read [`references/evidence-to-blog.md`](references/evidence-to-blog.md) for the input/output contract and responsibility matrix.

## How to Run

From the `tech-blog-pub` root, create a private working manifest from `templates/evidence-manifest.example.json`, then run through the `terminal` tool:

```bash
python3 .cursor/skills/rocpai-forge-blog/scripts/build_article_brief.py \
  --manifest <manifest.json> \
  --wiki-root <llm-wiki-root> \
  --out <article-brief.json>
```

After writing the post with matching brief and `meta.toml` publication state `false`:

```bash
python3 .cursor/skills/rocpai-forge-blog/scripts/validate_blog_release.py \
  --post-dir <category/slug> \
  --brief <article-brief.json> \
  --report <validation-report.json>
```

Only after review changes `publish = true`, run the release gate:

```bash
python3 .cursor/skills/rocpai-forge-blog/scripts/validate_blog_release.py \
  --post-dir <category/slug> \
  --brief <article-brief.json> \
  --check-external \
  --require-publish \
  --report <validation-report.json>
```

## Procedure

1. **Manifest evidence.** Copy `templates/evidence-manifest.example.json` outside the public repo and fill it against `templates/evidence-manifest.schema.json`. Completion: every source and media path is repo-relative, date/tags are set, every claim has one unique ID and strict RFC 6901 pointer, and `publish` is `false` during drafting.
2. **Freeze facts.** Record exact expected values, scope, unit, hardware, runtime, caveat, required files, aliases, story boundary, and rejected claims. Completion: the evidence owner accepts the manifest without inferred claims.
3. **Build the brief.** Run `build_article_brief.py`. Completion: deterministic JSON is produced with source hashes and no absolute source paths or complete evidence dump.
4. **Copy declared media.** Copy each approved source to its unique manifest destination under the post's `assets/` tree. Completion: every declared destination exists with the declared SHA-256, no undeclared asset exists, likely text assets pass public-safety scanning, every file under `assets/code/` is valid UTF-8 and scanned regardless of suffix, and no link or symlink escapes the post directory. External Markdown or HTML media is forbidden; media must be self-contained here.
5. **Write detailed first.** Start from `templates/README-details.template.md`; include claim markers directly after text containing each value or alias. Completion: all `README-details.md` requirements in `required_in` are covered in Chinese and English narrative.
6. **Derive concise.** Start from `templates/README.template.md` and derive it only from the reviewed detailed article. Completion: no new claim appears and both files link to each other.
7. **Validate the draft.** Create exactly matching `meta.toml` (slug/date/author/tags/titles/publish) with `publish = false`, then run `validate_blog_release.py`. Completion: report status is `draft`; external links are either explicitly skipped in the report or checked; human review covers semantic equivalence, scope, caveats, boundary, and rejected claims.
8. **Release through review.** After approval, set `publish = true` in the private manifest, rebuild the brief, set matching `meta.toml`, and run with `--require-publish --check-external`. Completion: each extracted HTTP(S) link, including Markdown autolinks, returns a non-error response through public-only redirects and the release report passes. DNS and redirect screening rejects loopback, private, link-local, multicast, reserved, and unspecified resolutions, but cannot make arbitrary untrusted network access perfectly safe. Then use a branch and PR as required by `AGENTS.md`; never push `main` directly.

## New-machine Bootstrap

The optional existing helper clones the source and Hugo repositories as siblings and runs one sync. It is not required for evidence conversion:

```bash
bash .cursor/skills/rocpai-forge-blog/scripts/bootstrap.sh [WORK_DIR]
```

## Pitfalls

- A JSON pointer resolving does not justify broader wording; preserve its declared scope and caveat.
- Do not select an evidence object merely to avoid listing claims; select the smallest supporting value.
- Do not hand-edit the generated brief. Change evidence or manifest, then rebuild.
- `publish = false` is a successful draft state, not a failed validation.
- Hash validation does not prove licensing, consent, visual correctness, or accessibility.
- Marker/value matching is structural only (and ignores hidden HTML comments near markers). It cannot understand prose or prove bilingual semantic equivalence, scope, caveats, boundaries, or rejected-claim coverage; a human must review those semantics.
- Python 3.11+ uses `tomllib`; Python 3.10 supports only the strict flat canonical sidecar described in the reference.
- Windows users can run both Python scripts; the optional bootstrap helper requires Bash.

## Verification

A complete draft has:

- a deterministic brief built from schema version 1;
- self-contained, hash-matched assets;
- bilingual `README-details.md` written before and linked with bilingual `README.md`;
- exactly matching slug, date, author, unique tags, titles, and publish state in `meta.toml`, with `<category>/<slug>` directory shape;
- complete known claim coverage in each Chinese and English section with nearby values or aliases;
- no machine-local paths or secret patterns;
- a passing draft report while `publish = false`;
- a passing `--require-publish` report only after review; and
- branch/PR delivery with no direct push to `main`.
