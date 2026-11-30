#!/usr/bin/env python3
"""Validate a bilingual evidence-backed blog post release."""

import argparse
from datetime import date
import hashlib
import html
import ipaddress
import json
from pathlib import Path
import re
import socket
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from article_contract import reject_unsafe_text, strict_json_loads, validate_brief

try:
    import tomllib
except ImportError:  # Python 3.10: strict canonical-sidecar fallback below.
    tomllib = None

HTML_COMMENT_RE = re.compile(r"<!--(.*?)-->", re.DOTALL)
CLAIM_COMMENT_RE = re.compile(r"\s*claim:\s*([^>]+?)\s*")
INLINE_LINK_RE = re.compile(r"(!?)\[[^\]]*\]\((?:<([^>]+)>|([^\s)]+))(?:\s+['\"][^'\"]*['\"])?\)")
REFERENCE_DEF_RE = re.compile(r"^[ \t]{0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))", re.MULTILINE)
REFERENCE_USE_RE = re.compile(r"(!?)\[([^\]]*)\]\[([^\]]*)\]")
HTML_LINK_RE = re.compile(
    r"\b(href|srcset|src|poster)\s*=\s*(?:(['\"])(.*?)\2|([^\s>]+))",
    re.IGNORECASE,
)
HTML_MEDIA_HREF_RE = re.compile(
    r"<\s*(?:image|img|video|audio|source|track|object|embed|iframe)\b[^>]*"
    r"\bhref\s*=\s*(?:(['\"])(.*?)\1|([^\s>]+))",
    re.IGNORECASE,
)
AUTOLINK_RE = re.compile(r"<(https?://[^\s<>]+)>", re.IGNORECASE)
TEXT_ASSET_SUFFIXES = {".txt", ".md", ".json", ".toml", ".yaml", ".yml", ".py", ".sh", ".bash", ".js", ".ts", ".c", ".cc", ".cpp", ".h", ".hpp", ".rs", ".go", ".ini", ".cfg", ".conf", ".csv", ".xml", ".html", ".css", ".sql", ".log", ".svg", ".srt"}
META_KEYS = {"slug", "date", "author", "tags", "title_zh", "title_en", "publish"}


def _parse_canonical_toml_310(text: str) -> dict[str, Any]:
    """Parse only this workflow's canonical flat sidecar on Python 3.10."""
    result: dict[str, Any] = {}
    string_re = re.compile(r'"([^"\\]*(?:\\.[^"\\]*)*)"\Z')
    for number, original in enumerate(text.splitlines(), 1):
        line = original.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([a-z_]+)\s*=\s*(.+)", line)
        if not match or match.group(1) in result:
            raise ValueError(f"meta.toml line {number} is not canonical")
        key, raw = match.groups()
        if raw in {"true", "false"}:
            value: Any = raw == "true"
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            value = raw
        elif string_re.fullmatch(raw):
            value = json.loads(raw)
        elif raw.startswith("[") and raw.endswith("]"):
            try:
                value = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"meta.toml line {number} has invalid array") from exc
            if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
                raise ValueError(f"meta.toml line {number} must be a string array")
        else:
            raise ValueError(f"meta.toml line {number} has unsupported value")
        result[key] = value
    return result


def read_meta(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if tomllib is None:
        result = _parse_canonical_toml_310(text)
    else:
        result = tomllib.loads(text)
    if set(result) != META_KEYS:
        raise ValueError("meta.toml must contain exactly slug, date, author, tags, title_zh, title_en, publish")
    if isinstance(result.get("date"), date):
        result["date"] = result["date"].isoformat()
    for key in ("slug", "date", "author", "title_zh", "title_en"):
        if type(result.get(key)) is not str or not result[key].strip():
            raise ValueError(f"meta.toml {key} must be a non-empty string")
    if type(result.get("publish")) is not bool:
        raise ValueError("meta.toml publish must be boolean")
    if (not isinstance(result.get("tags"), list) or not result["tags"] or
            not all(isinstance(x, str) and x.strip() for x in result["tags"]) or
            len(result["tags"]) != len(set(result["tags"]))):
        raise ValueError("meta.toml tags must be nonempty and unique")
    return result


def read_immutable_bytes(path: Path) -> bytes:
    return path.read_bytes()


def decode_url_path(path: str) -> str:
    decoded = path
    for _ in range(5):
        newer = unquote(decoded)
        if newer == decoded:
            return decoded
        decoded = newer
    raise ValueError("excessively encoded URL path")


def extract_links(text: str, name: str, errors: list[str]) -> list[tuple[str, bool]]:
    links = [(match.group(2) or match.group(3), bool(match.group(1)))
             for match in INLINE_LINK_RE.finditer(text)]
    definitions: dict[str, str] = {}
    for match in REFERENCE_DEF_RE.finditer(text):
        target = match.group(2) or match.group(3)
        definitions[match.group(1).strip().casefold()] = target
        links.append((target, False))
    for match in REFERENCE_USE_RE.finditer(text):
        label = (match.group(3) or match.group(2)).strip().casefold()
        if label in definitions:
            links.append((definitions[label], bool(match.group(1))))
        else:
            errors.append(f"undefined reference link in {name}: {label}")
    for match in HTML_LINK_RE.finditer(text):
        attribute = match.group(1).lower()
        target = match.group(3) or match.group(4)
        if attribute == "srcset":
            for candidate in target.split(","):
                parts = candidate.strip().split()
                if parts:
                    links.append((parts[0], True))
        else:
            links.append((target, attribute != "href"))
    links.extend(((match.group(2) or match.group(3)), True)
                 for match in HTML_MEDIA_HREF_RE.finditer(text))
    links.extend((match.group(1), False) for match in AUTOLINK_RE.finditer(text))
    return links


def validate_link(post_dir: Path, name: str, raw_target: str, errors: list[str]) -> tuple[str | None, str | None]:
    target_text = html.unescape(raw_target.strip())
    if "\\" in target_text:
        errors.append(f"local link has unsafe backslash in {name}: {raw_target}")
        return None, None
    parsed = urlsplit(target_text)
    if not parsed.scheme and parsed.netloc:
        target_text = "https:" + target_text
        parsed = urlsplit(target_text)
    if parsed.scheme.lower() in {"http", "https"}:
        if parsed.username is not None or parsed.password is not None:
            errors.append(f"external link failed public safety check in {name}: credentials are forbidden")
            return None, None
        return None, target_text
    if parsed.scheme or parsed.netloc:
        return None, None
    if not parsed.path and parsed.fragment:
        return None, None
    try:
        decoded = decode_url_path(parsed.path)
    except ValueError:
        errors.append(f"local link has invalid encoding in {name}: {raw_target}")
        return None, None
    target = (post_dir / decoded).resolve()
    try:
        target.relative_to(post_dir)
    except ValueError:
        errors.append(f"local link escapes post directory in {name}: {raw_target}")
        return decoded, None
    if not target.exists():
        errors.append(f"local link target missing in {name}: {raw_target}")
    return target.relative_to(post_dir).as_posix(), None


def ensure_public_http_url(url: str, *, resolver=socket.getaddrinfo) -> None:
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("external URL must use HTTP(S) with a hostname")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("external URL credentials are forbidden")
    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    addresses = resolver(parsed.hostname, port, type=socket.SOCK_STREAM)
    if not addresses:
        raise ValueError("external hostname did not resolve")
    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if (not ip.is_global or ip.is_loopback or ip.is_private or ip.is_link_local or
                ip.is_multicast or ip.is_reserved or ip.is_unspecified):
            raise ValueError(f"external URL resolves to non-public address: {ip}")


class PublicOnlyRedirectHandler(HTTPRedirectHandler):
    def __init__(self, *, resolver=socket.getaddrinfo):
        super().__init__()
        self.resolver = resolver

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ensure_public_http_url(newurl, resolver=self.resolver)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_external_url(url: str, timeout: float, *, resolver=socket.getaddrinfo,
                       opener_factory=build_opener) -> str | None:
    headers = {"User-Agent": "rocPAI-Forge-blog-validator/1.0"}
    head_error: Exception | None = None
    try:
        ensure_public_http_url(url, resolver=resolver)
        opener = opener_factory(PublicOnlyRedirectHandler(resolver=resolver))
    except (OSError, ValueError) as exc:
        return str(exc)
    try:
        request = Request(url, headers=headers, method="HEAD")
        with opener.open(request, timeout=timeout) as response:
            if response.status >= 400:
                return f"HTTP {response.status}"
        return None
    except HTTPError as exc:
        if exc.code not in {403, 405, 501}:
            return f"HTTP {exc.code}"
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        # Some servers do not support HEAD; retry GET before failing.
        head_error = exc
    else:
        head_error = None
    try:
        request = Request(url, headers={**headers, "Range": "bytes=0-0"}, method="GET")
        with opener.open(request, timeout=timeout) as response:
            if response.status >= 400:
                return f"HTTP {response.status}"
        return None
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        return str(exc if exc else head_error)


def language_sections(text: str, name: str, errors: list[str]) -> dict[str, tuple[int, int]]:
    zh = re.search(r"^## 中文\s*$", text, re.MULTILINE)
    en = re.search(r"^## English\s*$", text, re.MULTILINE)
    if not zh or not en or zh.start() >= en.start():
        errors.append(f"{name} must contain ordered bilingual headings")
        return {}
    return {"Chinese": (zh.end(), en.start()), "English": (en.end(), len(text))}


def validate_assets(post_dir: Path, brief: dict[str, Any], errors: list[str]) -> int:
    checks = 0
    declared = {item["destination"]: item for item in brief["media"]}
    for destination, item in declared.items():
        checks += 1
        lexical = post_dir / destination
        resolved = lexical.resolve()
        try:
            resolved.relative_to(post_dir)
        except ValueError:
            errors.append(f"declared asset escapes post directory: {destination}")
            continue
        if not resolved.is_file():
            errors.append(f"declared asset missing: {destination}")
            continue
        data = read_immutable_bytes(resolved)
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            errors.append(f"declared asset SHA-256 mismatch: {destination}")
        if destination.startswith("assets/code/") or resolved.suffix.lower() in TEXT_ASSET_SUFFIXES:
            try:
                reject_unsafe_text(data.decode("utf-8"), destination)
            except (UnicodeDecodeError, ValueError) as exc:
                errors.append(f"declared asset public safety failure: {destination}: {exc}")
    assets = post_dir / "assets"
    if assets.exists():
        for path in assets.rglob("*"):
            if path.is_file() or path.is_symlink():
                relative = path.relative_to(post_dir).as_posix()
                checks += 1
                if relative not in declared:
                    errors.append(f"undeclared file under post/assets: {relative}")
    return checks


def validate(post_dir: Path, brief: dict[str, Any], require_publish: bool,
             check_external: bool = False, external_timeout: float = 5.0) -> tuple[list[str], int, str, str]:
    validate_brief(brief)
    errors: list[str] = []
    checks = 0
    texts: dict[str, str] = {}
    sections: dict[str, dict[str, tuple[int, int]]] = {}
    local_links: dict[str, set[str]] = {}
    external_urls: set[str] = set()
    declared_media = {item["destination"] for item in brief["media"]}

    article = brief["article"]
    checks += 2
    if post_dir.name != article["slug"]:
        errors.append("post directory name does not agree with brief slug")
    if post_dir.parent.name != article["category"]:
        errors.append("post parent directory does not agree with brief category")

    for name in ("README.md", "README-details.md"):
        path = post_dir / name
        checks += 1
        if not path.is_file():
            errors.append(f"missing {name}")
            continue
        text = path.read_text(encoding="utf-8")
        texts[name] = text
        sections[name] = language_sections(text, name, errors)
        checks += 1
        try:
            reject_unsafe_text(text, name)
        except ValueError:
            errors.append(f"{name} failed public safety check")
        local_links[name] = set()
        for raw_target, is_media in extract_links(text, name, errors):
            checks += 1
            if is_media:
                media_target = html.unescape(raw_target.strip())
                media_url = urlsplit(media_target)
                if media_url.scheme and media_url.scheme.lower() not in {"http", "https"}:
                    errors.append(f"external media scheme is forbidden in {name}: {raw_target}")
                    continue
            local, external = validate_link(post_dir, name, raw_target, errors)
            if local is not None:
                local_links[name].add(local)
                if is_media and local not in declared_media:
                    errors.append(f"local media is not a declared asset in {name}: {raw_target}")
            if external:
                if is_media:
                    errors.append(f"external media is forbidden in {name}: {raw_target}")
                else:
                    external_urls.add(external)

    if "README.md" in texts and "README-details.md" not in local_links["README.md"]:
        errors.append("README.md must link to README-details.md")
    if "README-details.md" in texts and "README.md" not in local_links["README-details.md"]:
        errors.append("README-details.md must link to README.md")

    meta_path = post_dir / "meta.toml"
    checks += 1
    if not meta_path.is_file():
        errors.append("missing or invalid meta.toml")
        meta: dict[str, Any] = {}
    else:
        try:
            reject_unsafe_text(meta_path.read_text(encoding="utf-8"), "meta.toml")
            meta = read_meta(meta_path)
        except (OSError, ValueError) as exc:
            if "public safety" in str(exc) or "unsafe secret" in str(exc):
                errors.append("meta.toml failed public safety check")
            else:
                errors.append(f"missing or invalid meta.toml: {exc}")
            meta = {}
    for key in META_KEYS:
        checks += 1
        if type(meta.get(key)) is not type(article.get(key)) or meta.get(key) != article.get(key):
            errors.append(f"meta.toml {key} does not agree with brief")
    publish = meta.get("publish") is True
    if require_publish:
        if not publish:
            errors.append("publish gate requires publish = true")
    elif publish:
        errors.append("publish = true requires --require-publish")
    status = "release" if publish and require_publish else "draft"

    known = {claim["id"]: claim for claim in brief["claims"]}
    coverage = {claim_id: set() for claim_id in known}
    for name, text in texts.items():
        for language, (start, end) in sections.get(name, {}).items():
            section = text[start:end]
            for comment in HTML_COMMENT_RE.finditer(section):
                marker = CLAIM_COMMENT_RE.fullmatch(comment.group(1))
                if marker is None:
                    continue
                ids = [part.strip() for part in marker.group(1).split(",")]
                for claim_id in ids:
                    checks += 1
                    claim = known.get(claim_id)
                    if claim is None:
                        errors.append(f"unknown claim ID {claim_id} in {name} {language}")
                        continue
                    coverage[claim_id].add((name, language))
                    prose_before_marker = HTML_COMMENT_RE.sub("", section[:comment.start()])
                    nearby = prose_before_marker[-500:]
                    values = [str(claim["value"]), *claim["value_aliases"]]
                    if not any(value in nearby for value in values):
                        errors.append(f"claim {claim_id} value absent near marker in {name} {language}")
    for claim_id, claim in known.items():
        for target in claim["required_in"]:
            for language in ("Chinese", "English"):
                checks += 1
                if (target, language) not in coverage[claim_id]:
                    errors.append(f"claim {claim_id} missing required coverage in {target} {language}")

    checks += validate_assets(post_dir, brief, errors)

    if require_publish and external_urls and not check_external:
        errors.append("release with external links requires --check-external")
    external_status = "none" if not external_urls else "skipped"
    if check_external and external_urls:
        external_status = "checked"
        for url in sorted(external_urls):
            checks += 1
            failure = check_external_url(url, external_timeout)
            if failure:
                errors.append(f"external link failed: {url}: {failure}")
                external_status = "failed"
    return errors, checks, status, external_status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--post-dir", required=True, type=Path)
    parser.add_argument("--brief", required=True, type=Path)
    parser.add_argument("--require-publish", action="store_true")
    parser.add_argument("--check-external", action="store_true")
    parser.add_argument("--external-timeout", type=float, default=5.0)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        brief = strict_json_loads(args.brief.read_text(encoding="utf-8"))
        errors, checks, status, external_status = validate(
            args.post_dir.resolve(), brief, args.require_publish,
            args.check_external, args.external_timeout,
        )
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        errors, checks, status, external_status = [str(exc)], 0, "invalid", "not-run"
    report = {
        "check_count": checks,
        "errors": errors,
        "external_links": external_status,
        "pass": not errors,
        "status": status,
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        return 2
    print(f"PASS: {status} ({checks} checks; external links: {external_status})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
