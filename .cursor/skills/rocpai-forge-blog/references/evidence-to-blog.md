# Evidence-to-blog contract

This workflow converts frozen, public-safe llm-wiki evidence into a reviewable blog draft. `AGENTS.md` remains authoritative for repository structure, writing, and publication.

## Input contract

Start from `templates/evidence-manifest.schema.json`; use `templates/evidence-manifest.example.json` only as a shape example. The manifest is JSON with `schema_version: 1` and:

- `article`: category, slug, ISO `date`, unique nonempty `tags`, bilingual titles, author, audience, and publication state. Use `publish: false` while drafting; after human approval, rebuild a release brief with `publish: true` so it exactly matches release metadata.
- `sources`: exactly three existing paths relative to the wiki root: `project_page`, `evidence_json`, and `raw_record`.
- `claims`: unique IDs and JSON pointers into `evidence_json`. Each claim freezes scope, unit, hardware, runtime, caveat, required target files, and accepted display aliases. `expected`, when present, must exactly equal the resolved JSON value.
- `story`: problem, result, boundary, and claims explicitly rejected by the evidence owner.
- `media`: an existing wiki-relative source, a destination under `assets/{images,videos,gifs,code}/`, `public_safe: true`, and the source SHA-256.

Paths must remain inside the wiki root. Do not place credentials, private-key material, tokens, passwords, machine-local paths selected as claim values, or unpublished personal information in the manifest. Machine-local paths elsewhere in SHARP evidence are not copied and do not by themselves block conversion.

## Output contract

`build_article_brief.py` writes deterministic JSON containing only the article identity, story, selected claim records and resolved values, public media destinations, and source SHA-256 values. It does not copy complete evidence documents, media source paths, or absolute source paths.

The brief freezes facts for drafting; it does not copy media. Copy each verified source to its declared destination and retain the destination hash in the brief.

## Claim discipline

1. Give every publishable factual result a stable claim ID.
2. Point to the smallest scalar evidence value that supports the wording.
3. Preserve scope, unit, hardware, runtime, and caveat in both language versions.
4. Put `<!-- claim: ID -->` immediately after nearby text containing the exact resolved value or a declared `value_aliases` entry in both the Chinese and English section of every required file.
5. List every file that must carry the claim in `required_in`.
6. Do not infer rankings, causality, general performance, or unsupported platform coverage.

Multiple IDs may share a marker: `<!-- claim: ID1, ID2 -->`. Each nearby value must still be present.

## Responsibility matrix

| Role | Owns | Must verify |
|---|---|---|
| Evidence owner | Source records, pointers, expected values, rejected claims | Facts are frozen and source files are public-safe inputs |
| Article author | Detailed bilingual narrative, concise derivation, claim markers | Wording stays inside scope and both versions agree |
| Media owner | Source selection, destination, SHA-256, public-safe approval | Copied asset matches the manifest and is self-contained |
| Reviewer | Technical accuracy, public safety, readability | Validator passes while `publish = false`; every limitation is visible |
| Publisher | Final metadata and PR | Review is complete before changing `publish = true`; branch/PR only |

One person may hold several roles, but the checks do not disappear.

## Rejected claims

`story.rejected_claims` is an explicit guardrail, not optional background. Include each rejection and `story.boundary` explicitly in both languages in the detailed article and retain material boundaries in both languages in the concise article. This is a human review gate: the validator cannot determine whether paraphrases are semantically equivalent or preserve scope and caveats. If new evidence changes a rejection, update the evidence record and manifest, rebuild the brief, and review again; do not alter factual fields in the brief by hand. The publication state is changed in the reviewed manifest and the brief is rebuilt.

## Public safety

- Treat `tech-blog-pub` and every committed asset as public.
- Copy only declared assets into the post; never link to private wiki files or machine-local sources. Markdown and HTML images/media must be self-contained under the post's declared `assets/` tree; external media URLs are rejected while ordinary HTTP(S) CTA links may be checked.
- Reject passwords, bearer authorization, private/API tokens, private keys, GitHub PATs, AWS keys, and absolute `/home/`, `/data/`, `/Users/`, or Windows user paths in public output. Benign metric prose such as `output token: 13` is allowed.
- Keep raw logs, large checkpoints, internal hostnames, user names, and unrelated evidence out of the brief and post.
- Use source hashes for provenance, not source path disclosure.

## Limitations

- Structural validation is stdlib-only and does not replace technical or legal review.
- JSON pointers prove where a value came from, not that the experiment design was sound.
- A matching media hash proves byte identity, not visual correctness, consent, licensing, or accessibility.
- Claim-marker checks are bounded to each language section and marker vicinity; they cannot judge semantic equivalence, scope, caveats, translations, boundaries, or rejected-claim paraphrases. Human review remains mandatory.
- The release validator parses inline/reference Markdown links, Markdown HTTP(S) autolinks, and HTML `href`/`src`; HTML entities and percent-encoded path/secret forms are canonicalized before checks. It rejects local traversal, backslash paths, symlink escapes, external media, and credential-bearing URLs; verifies the exact declared asset allowlist and hashes; scans likely text assets; and requires valid UTF-8 plus scanning for every file under `assets/code/`. Draft external links may be reported as skipped; a release containing HTTP(S) links must use `--check-external`. If no external URL exists, the report says `none`, even when checking was requested.
- External checks resolve hostnames before requesting and reject any loopback, private, link-local, multicast, reserved, or unspecified result. Every redirect target is screened the same way. These DNS checks reduce SSRF risk but do not make arbitrary untrusted network access perfectly safe (for example, DNS can change between validation and connection).
- Python 3.11+ uses `tomllib`. Python 3.10 accepts only the documented flat canonical `meta.toml` sidecar syntax (quoted strings, ISO date, string-array tags, and boolean publish); other TOML constructs fail closed.
- The validator does not publish, commit, push, or open a PR.
