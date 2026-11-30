#!/usr/bin/env python3
"""Build a public, deterministic article brief from an evidence manifest."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

from article_contract import (
    reject_secrets,
    reject_unsafe_text,
    resolve_pointer,
    strict_json_loads,
    validate_manifest,
)


def read_immutable_bytes(path: Path) -> bytes:
    return path.read_bytes()


def safe_repo_file(root: Path, value: Any, label: str) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute():
        raise ValueError(f"{label} must be a safe repo-relative path")
    candidate = (root / value).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"{label} must be a safe repo-relative path") from exc
    if not candidate.is_file():
        raise ValueError(f"{label} must be a safe repo-relative path that exists")
    return candidate


def exact_json_equal(left: Any, right: Any) -> bool:
    """Compare JSON type and value without Python's bool/int equivalence."""
    def json_type(value: Any) -> str:
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, (int, float)):
            return "number"
        if isinstance(value, str):
            return "string"
        if isinstance(value, list):
            return "array"
        return "object"
    return json_type(left) == json_type(right) and left == right


def build(manifest_path: Path, wiki_root: Path) -> dict[str, Any]:
    manifest = strict_json_loads(manifest_path.read_text(encoding="utf-8"))
    validate_manifest(manifest)
    sources = manifest["sources"]
    if not isinstance(sources, dict) or set(sources) != {"project_page", "evidence_json", "raw_record"}:
        raise ValueError("source contract requires exactly project_page, evidence_json, and raw_record")
    source_paths = {
        name: safe_repo_file(wiki_root, relative, f"sources.{name}")
        for name, relative in sources.items()
    }
    source_bytes = {name: read_immutable_bytes(path) for name, path in source_paths.items()}
    source_text = {name: data.decode("utf-8") for name, data in source_bytes.items()}
    for name, text in source_text.items():
        reject_unsafe_text(text, f"sources.{name}", reject_paths=False)
    # Raw evidence may legitimately contain machine-local SHARP paths and unrelated
    # private fields. Only values copied into the public brief are safety-scanned.
    evidence = strict_json_loads(source_text["evidence_json"])
    reject_secrets(evidence, "decoded evidence", reject_paths=False)
    claims = []
    for claim in manifest["claims"]:
        try:
            value = resolve_pointer(evidence, claim["pointer"])
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"claim {claim.get('id', '<unknown>')} pointer does not resolve: {exc}") from exc
        if "expected" in claim and not exact_json_equal(value, claim["expected"]):
            raise ValueError(f"claim {claim['id']} expected value does not match evidence")
        if isinstance(value, (dict, list)):
            raise ValueError(f"claim {claim['id']} must select one JSON scalar")
        if isinstance(value, str):
            if re.match(r"^(?:/(?:home|data|Users)/|[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/])", value, re.I):
                raise ValueError(f"claim {claim['id']} selected value is a local absolute path")
            reject_unsafe_text(value, f"claim {claim['id']} selected value")
        selected = dict(claim)
        selected["value"] = value
        claims.append(selected)

    media = []
    for index, item in enumerate(manifest["media"]):
        source = safe_repo_file(wiki_root, item["source"], f"media[{index}].source")
        source_data = read_immutable_bytes(source)
        if hashlib.sha256(source_data).hexdigest() != item["sha256"]:
            raise ValueError(f"media[{index}] SHA-256 mismatch")
        media.append({key: value for key, value in item.items() if key != "source"})

    brief = {
        "schema_version": 1,
        "article": manifest["article"],
        "story": manifest["story"],
        "claims": claims,
        "media": media,
        "source_sha256": {name: hashlib.sha256(source_bytes[name]).hexdigest()
                          for name in sorted(source_bytes)},
    }
    # Defense in depth: scan the decoded object that is actually serialized.
    from article_contract import validate_brief
    validate_brief(brief)
    return brief


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--wiki-root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        brief = build(args.manifest, args.wiki_root.resolve())
    except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(brief, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
