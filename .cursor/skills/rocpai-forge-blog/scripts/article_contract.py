"""Shared strict contracts and public-safety checks for evidence-backed posts."""

from datetime import date
import html
import json
import re
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import unquote

SCHEMA_VERSION = 1
POST_FILES = {"README.md", "README-details.md"}
ASSET_KINDS = {"images", "videos", "gifs", "code"}
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*\Z")
SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
CATEGORY_RE = re.compile(r"[A-Za-z0-9]+(?:[A-Za-z0-9_-]*[A-Za-z0-9])?\Z")

# Require credential context and a nontrivial value. Intentionally do not flag
# prose such as "output token: 13", "token count", "tokenizer", or
# "secret = sauce".
CREDENTIAL_RE = re.compile(
    r"(?:"
    r"github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|"
    r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|"
    r"\bAuthorization\s*:\s*(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{8,}|"
    r"\bAWS_SECRET_ACCESS_KEY\b\s*[:=]\s*[A-Za-z0-9/+=]{16,}|"
    r"\b(?:password|passwd|private[_-]?token|api[_-]?token|api[_-]?key|"
    r"access[_-]?token|client[_-]?secret|credential)\b\s*[:=]\s*\S{6,}"
    r")",
    re.IGNORECASE | re.MULTILINE,
)
LOCAL_PATH_RE = re.compile(
    r"(?:^|[\s(`'\"=])/(?:home|data|Users)/[^\s)`'\"]+|"
    r"\b[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/][^\s)`'\"]+",
    re.IGNORECASE | re.MULTILINE,
)
SECRET_KEY_RE = re.compile(
    r"^(?:password|passwd|private[_-]?token|api[_-]?(?:key|token)|"
    r"access[_-]?token|authorization|client[_-]?secret|credential|"
    r"aws_secret_access_key)$",
    re.IGNORECASE,
)


def strict_json_loads(text: str) -> Any:
    def reject_constant(value: str) -> Any:
        raise ValueError(f"non-finite JSON number is forbidden: {value}")
    return json.loads(text, parse_constant=reject_constant)


def reject_unsafe_text(text: str, location: str, *, reject_paths: bool = True) -> None:
    canonical = text
    for _ in range(5):
        decoded = unquote(html.unescape(canonical))
        if decoded == canonical:
            break
        canonical = decoded
    else:
        if unquote(html.unescape(canonical)) != canonical:
            raise ValueError(f"excessively encoded text at {location}")
    if CREDENTIAL_RE.search(canonical):
        raise ValueError(f"unsafe secret value at {location}")
    if reject_paths and LOCAL_PATH_RE.search(canonical):
        raise ValueError(f"{location} failed public safety check")


def reject_secrets(value: Any, location: str = "value", *, reject_paths: bool = True) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if SECRET_KEY_RE.fullmatch(str(key)):
                raise ValueError(f"unsafe secret key at {location}.{key}")
            reject_secrets(child, f"{location}.{key}", reject_paths=reject_paths)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            reject_secrets(child, f"{location}[{index}]", reject_paths=reject_paths)
    elif isinstance(value, str):
        reject_unsafe_text(value, location, reject_paths=reject_paths)


def reject_extra_keys(value: dict[str, Any], allowed: set[str], label: str) -> None:
    extras = set(value) - allowed
    if extras:
        raise ValueError(f"{label} has unexpected fields: {', '.join(sorted(extras))}")


def require_nonempty_string(value: Any, label: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")


def validate_date(value: Any, label: str) -> None:
    if not isinstance(value, str):
        raise ValueError(f"{label} must be YYYY-MM-DD")
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid YYYY-MM-DD date") from exc


def validate_article(article: Any, label: str, *, require_draft: bool) -> None:
    if not isinstance(article, dict):
        raise ValueError(f"{label} must be an object")
    allowed = {"category", "slug", "date", "tags", "title_zh", "title_en", "author", "audience", "publish"}
    reject_extra_keys(article, allowed, label)
    if set(article) != allowed:
        raise ValueError(f"{label} must contain exactly {', '.join(sorted(allowed))}")
    for key in ("category", "slug", "title_zh", "title_en", "author"):
        require_nonempty_string(article.get(key), f"{label}.{key}")
    if not CATEGORY_RE.fullmatch(article["category"]):
        raise ValueError(f"{label}.category must be a safe identifier")
    if not SLUG_RE.fullmatch(article["slug"]):
        raise ValueError(f"{label}.slug must be lowercase kebab-case")
    validate_date(article.get("date"), f"{label}.date")
    for key in ("tags", "audience"):
        values = article.get(key)
        if not isinstance(values, list) or not values or not all(isinstance(x, str) and x.strip() for x in values):
            raise ValueError(f"{label}.{key} must be a non-empty string array")
        if len(values) != len(set(values)):
            raise ValueError(f"{label}.{key} must contain unique values")
    if not isinstance(article.get("publish"), bool):
        raise ValueError(f"{label}.publish must be boolean")
    if require_draft and article["publish"] is not False:
        raise ValueError(f"{label}.publish must be false until review")


def validate_story(story: Any, label: str) -> None:
    if not isinstance(story, dict):
        raise ValueError(f"{label} must be an object")
    allowed = {"problem", "result", "boundary", "rejected_claims"}
    reject_extra_keys(story, allowed, label)
    if set(story) != allowed:
        raise ValueError(f"{label} is missing required fields")
    for key in ("problem", "result", "boundary"):
        require_nonempty_string(story[key], f"{label}.{key}")
    rejected = story["rejected_claims"]
    if not isinstance(rejected, list) or not all(isinstance(x, str) and x.strip() for x in rejected):
        raise ValueError(f"{label}.rejected_claims must be a string array")


def validate_pointer_syntax(pointer: Any, label: str) -> None:
    if not isinstance(pointer, str) or (pointer and not pointer.startswith("/")):
        raise ValueError(f"{label} must be an RFC 6901 JSON pointer")
    if re.search(r"~(?:[^01]|$)", pointer):
        raise ValueError(f"{label} has malformed RFC 6901 escape")


def resolve_pointer(document: Any, pointer: str) -> Any:
    validate_pointer_syntax(pointer, "pointer")
    value = document
    if pointer == "":
        return value
    for raw in pointer[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if not re.fullmatch(r"0|[1-9][0-9]*", token):
                raise ValueError("array pointer index must be a non-negative canonical integer")
            index = int(token)
            if index >= len(value):
                raise IndexError(index)
            value = value[index]
        elif isinstance(value, dict):
            value = value[token]
        else:
            raise TypeError("pointer traverses a scalar")
    return value


def validate_claims(claims: Any, label: str, *, brief: bool) -> None:
    if not isinstance(claims, list) or not claims:
        raise ValueError(f"{label} must be a non-empty array")
    ids: set[str] = set()
    allowed = {"id", "pointer", "expected", "scope", "unit", "hardware", "runtime", "caveat", "required_in", "value_aliases"}
    if brief:
        allowed.add("value")
    required = allowed - {"expected"}
    for claim in claims:
        if not isinstance(claim, dict):
            raise ValueError(f"{label} entry must be an object")
        reject_extra_keys(claim, allowed, f"{label} entry")
        if not required <= set(claim):
            raise ValueError(f"{label} entry is missing required fields")
        claim_id = claim.get("id")
        if not isinstance(claim_id, str) or not ID_RE.fullmatch(claim_id):
            raise ValueError(f"{label} claim id must be a safe identifier")
        if claim_id in ids:
            raise ValueError(f"{label} claim id {claim_id} is duplicated")
        ids.add(claim_id)
        validate_pointer_syntax(claim.get("pointer"), f"{label} claim {claim_id}.pointer")
        for key in ("scope", "unit", "hardware", "runtime"):
            require_nonempty_string(claim.get(key), f"{label} claim {claim_id}.{key}")
        if not isinstance(claim.get("caveat"), str):
            raise ValueError(f"{label} claim {claim_id}.caveat must be a string")
        required_in = claim.get("required_in")
        if (not isinstance(required_in, list) or not required_in or
                any(x not in POST_FILES for x in required_in) or len(required_in) != len(set(required_in))):
            raise ValueError(f"{label} claim {claim_id}.required_in is invalid or duplicated")
        aliases = claim.get("value_aliases")
        if not isinstance(aliases, list) or not all(isinstance(x, str) and x.strip() for x in aliases) or len(aliases) != len(set(aliases)):
            raise ValueError(f"{label} claim {claim_id}.value_aliases must be a unique string array")
        if brief and isinstance(claim.get("value"), (dict, list)):
            raise ValueError(f"{label} claim {claim_id}.value must be a JSON scalar")
        if brief and isinstance(claim.get("value"), str) and not claim["value"].strip():
            raise ValueError(f"{label} claim {claim_id}.value must not be empty")


def validate_destination(value: Any, label: str) -> None:
    if not isinstance(value, str) or "\\" in value:
        raise ValueError(f"{label} must be a safe assets path")
    parts = PurePosixPath(value).parts
    if len(parts) < 3 or parts[0] != "assets" or parts[1] not in ASSET_KINDS or any(x in {"", ".", ".."} for x in parts):
        raise ValueError(f"{label} must be under assets/images, videos, gifs, or code")


def validate_media(media: Any, label: str, *, manifest: bool) -> None:
    if not isinstance(media, list):
        raise ValueError(f"{label} must be an array")
    destinations: set[str] = set()
    allowed = {"destination", "public_safe", "sha256"} | ({"source"} if manifest else set())
    for index, item in enumerate(media):
        item_label = f"{label}[{index}]"
        if not isinstance(item, dict):
            raise ValueError(f"{item_label} must be an object")
        reject_extra_keys(item, allowed, item_label)
        if set(item) != allowed:
            raise ValueError(f"{item_label} is missing required fields")
        validate_destination(item.get("destination"), f"{item_label}.destination")
        if item["destination"] in destinations:
            raise ValueError(f"{label} destination {item['destination']} is duplicated")
        destinations.add(item["destination"])
        if item.get("public_safe") is not True:
            raise ValueError(f"{item_label}.public_safe must be true")
        if not isinstance(item.get("sha256"), str) or not SHA256_RE.fullmatch(item["sha256"]):
            raise ValueError(f"{item_label}.sha256 must be lowercase SHA-256")
        if manifest:
            require_nonempty_string(item.get("source"), f"{item_label}.source")


def validate_manifest(manifest: Any) -> None:
    if not isinstance(manifest, dict):
        raise ValueError("manifest must be an object")
    # Scan decoded keys/values before shape validation so escaped credentials and
    # forbidden secret-named extension fields get an explicit safety failure.
    reject_secrets(manifest, "manifest")
    allowed = {"schema_version", "article", "sources", "claims", "story", "media"}
    reject_extra_keys(manifest, allowed, "manifest")
    if set(manifest) != allowed or manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("manifest schema_version must be 1 and all required fields must exist")
    validate_article(manifest["article"], "manifest article", require_draft=False)
    validate_story(manifest["story"], "manifest story")
    validate_claims(manifest["claims"], "manifest claims", brief=False)
    validate_media(manifest["media"], "media", manifest=True)
    reject_secrets({"article": manifest["article"], "story": manifest["story"], "claims": manifest["claims"]}, "manifest public output")


def validate_brief(brief: Any) -> None:
    if not isinstance(brief, dict):
        raise ValueError("brief must be an object")
    allowed = {"schema_version", "article", "story", "claims", "media", "source_sha256"}
    reject_extra_keys(brief, allowed, "brief")
    if set(brief) != allowed or brief.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("brief schema_version must be 1 and all required fields must exist")
    validate_article(brief["article"], "brief article", require_draft=False)
    validate_story(brief["story"], "brief story")
    validate_claims(brief["claims"], "brief claims", brief=True)
    validate_media(brief["media"], "brief media", manifest=False)
    hashes = brief["source_sha256"]
    if not isinstance(hashes, dict) or set(hashes) != {"project_page", "evidence_json", "raw_record"} or any(not isinstance(v, str) or not SHA256_RE.fullmatch(v) for v in hashes.values()):
        raise ValueError("brief source_sha256 is invalid")
    reject_secrets(brief, "brief")
