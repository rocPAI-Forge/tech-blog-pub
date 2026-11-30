import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "validate_blog_release.py"
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
import validate_blog_release as validator


class ValidateBlogReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.post = self.root / "PhysicalAI" / "example-post"
        (self.post / "assets" / "images").mkdir(parents=True)
        (self.post / "assets" / "images" / "result.png").write_bytes(b"image")
        self.brief = {
            "schema_version": 1,
            "article": {
                "slug": "example-post",
                "category": "PhysicalAI",
                "date": "2026-11-30",
                "tags": ["ROCm", "VLA"],
                "title_zh": "示例标题",
                "title_en": "Example Title",
                "author": "Example Author",
                "audience": ["engineers"],
                "publish": False,
            },
            "story": {"problem": "Problem", "result": "Result", "boundary": "Boundary", "rejected_claims": ["Rejected"]},
            "claims": [{
                "id": "C1",
                "pointer": "/result/seconds",
                "expected": 1.5,
                "value": 1.5,
                "scope": "single run",
                "unit": "seconds",
                "hardware": "accelerator",
                "runtime": "runtime",
                "caveat": "not a benchmark",
                "value_aliases": ["1.500 s"],
                "required_in": ["README.md", "README-details.md"],
            }],
            "media": [{"destination": "assets/images/result.png", "public_safe": True,
                       "sha256": hashlib.sha256(b"image").hexdigest()}],
            "source_sha256": {"project_page": "0" * 64, "evidence_json": "1" * 64, "raw_record": "2" * 64},
        }
        self.brief_path = self.root / "brief.json"
        self.report = self.root / "report.json"
        self.write_valid_post()

    def tearDown(self):
        self.tmp.cleanup()

    def write_valid_post(self, publish=False):
        self.brief["article"]["publish"] = publish
        concise = """# 示例标题
> Example Title

**语言 / Language:** [中文](#中文) · [English](#english)

→ 技术详解版 / Deep-dive: [README-details.md](README-details.md)

## 中文
结果为 1.5 秒。 <!-- claim: C1 -->

![结果](assets/images/result.png)

## English
The result was 1.5 seconds. <!-- claim: C1 -->
"""
        details = """# 示例标题（技术详解）
> Example Title — Deep Dive

**语言 / Language:** [中文](#中文) · [English](#english)

→ 精简版 / Concise digest: [README.md](README.md)

## 中文
详细测得 1.500 s。 <!-- claim: C1 -->

## English
The detailed result was 1.5 seconds. <!-- claim: C1 -->
"""
        (self.post / "README.md").write_text(concise, encoding="utf-8")
        (self.post / "README-details.md").write_text(details, encoding="utf-8")
        (self.post / "meta.toml").write_text(
            'slug = "example-post"\n'
            'date = 2026-11-30\n'
            'author = "Example Author"\n'
            'tags = ["ROCm", "VLA"]\n'
            'title_zh = "示例标题"\n'
            'title_en = "Example Title"\n'
            f'publish = {str(publish).lower()}\n', encoding="utf-8")

    def run_validator(self, *extra):
        self.brief_path.write_text(json.dumps(self.brief), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--post-dir", str(self.post),
             "--brief", str(self.brief_path), "--report", str(self.report), *extra],
            text=True, capture_output=True,
        )

    def test_validates_draft_and_writes_deterministic_report(self):
        first = self.run_validator()
        self.assertEqual(first.returncode, 0, first.stderr)
        first_bytes = self.report.read_bytes()
        second = self.run_validator()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first_bytes, self.report.read_bytes())
        report = json.loads(first_bytes)
        self.assertTrue(report["pass"])
        self.assertEqual(report["status"], "draft")
        self.assertGreater(report["check_count"], 0)

    def test_rejects_missing_claim_coverage(self):
        text = (self.post / "README-details.md").read_text(encoding="utf-8")
        (self.post / "README-details.md").write_text(text.replace("<!-- claim: C1 -->", ""), encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing required coverage", result.stderr)

    def test_rejects_unknown_claim_id(self):
        path = self.post / "README.md"
        path.write_text(path.read_text(encoding="utf-8") + "\nResult. <!-- claim: UNKNOWN -->\n", encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown claim ID UNKNOWN", result.stderr)

    def test_rejects_marker_without_nearby_value(self):
        path = self.post / "README.md"
        text = path.read_text(encoding="utf-8").replace(
            "结果为 1.5 秒。 <!-- claim: C1 -->", "结果已记录。 <!-- claim: C1 -->")
        path.write_text(text, encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("value absent near marker", result.stderr)

    def test_hidden_html_comments_cannot_satisfy_claim_values(self):
        path = self.post / "README.md"
        baseline = path.read_text(encoding="utf-8")
        replacements = (
            ("结果已记录。 <!-- 1.5 --> <!-- claim: C1 -->",
             "The result was recorded. <!-- 1.5 --> <!-- claim: C1 -->"),
            ("结果已记录。 <!-- 1.5 <!-- claim: C1 --> -->",
             "The result was recorded. <!-- 1.5 <!-- claim: C1 --> -->"),
        )
        for zh, en in replacements:
            with self.subTest(zh=zh):
                text = baseline.replace("结果为 1.5 秒。 <!-- claim: C1 -->", zh)
                text = text.replace("The result was 1.5 seconds. <!-- claim: C1 -->", en)
                path.write_text(text, encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)

    def test_publish_gate_requires_true(self):
        draft = self.run_validator("--require-publish")
        self.assertNotEqual(draft.returncode, 0)
        self.assertIn("publish gate", draft.stderr)
        self.write_valid_post(publish=True)
        release = self.run_validator("--require-publish")
        self.assertEqual(release.returncode, 0, release.stderr)
        self.assertEqual(json.loads(self.report.read_text(encoding="utf-8"))["status"], "release")

    def test_normal_validation_rejects_publish_true(self):
        self.write_valid_post(publish=True)
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--require-publish", result.stderr)

    def test_rejects_secrets_and_machine_local_paths(self):
        path = self.post / "README.md"
        baseline = path.read_text(encoding="utf-8")
        for unsafe in ("/home/user/private.log", "/data/private/run.log", "github_pat_abcdefghijklmnopqrstuvwxyz"):
            with self.subTest(unsafe=unsafe):
                path.write_text(baseline + "\n" + unsafe, encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("public safety", result.stderr)

    def test_rejects_secret_in_meta(self):
        path = self.post / "meta.toml"
        path.write_text(path.read_text(encoding="utf-8") + 'note = "password=hunter2"\n', encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("meta.toml failed public safety", result.stderr)

    def test_rejects_encoded_secrets_external_userinfo_and_code_logs(self):
        readme = self.post / "README.md"
        baseline = readme.read_text(encoding="utf-8")
        for unsafe in ("password%3Dhunter2", "password&#61;hunter2",
                       "password%25252525253Dhunter2",
                       "[credential](https://admin:hunter2@example.com/path)"):
            with self.subTest(unsafe=unsafe):
                readme.write_text(baseline + "\n" + unsafe + "\n", encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("safety", result.stderr)
        readme.write_text(baseline, encoding="utf-8")
        log = self.post / "assets" / "code" / "run.log"
        log.parent.mkdir(parents=True)
        log.write_text("password%3Dhunter2\n", encoding="utf-8")
        self.brief["media"].append({
            "destination": "assets/code/run.log", "public_safe": True,
            "sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
        })
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("public safety", result.stderr)

    def test_allows_noncredential_token_metrics(self):
        path = self.post / "README.md"
        path.write_text(
            path.read_text(encoding="utf-8")
            + "\nOutput token: 13. Token count = 256. Tokenizer: example.\n",
            encoding="utf-8",
        )
        result = self.run_validator()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_missing_or_escaped_local_assets(self):
        path = self.post / "README.md"
        baseline = path.read_text(encoding="utf-8")
        outside = self.root / "outside.png"
        outside.write_bytes(b"outside")
        for link in ("assets/images/missing.png", "../outside.png"):
            with self.subTest(link=link):
                path.write_text(baseline + f"\n![unsafe]({link})\n", encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("local link", result.stderr)

    def test_checks_reference_html_url_decoded_and_symlink_links(self):
        baseline = (self.post / "README.md").read_text(encoding="utf-8")
        outside = self.root / "outside.png"
        outside.write_bytes(b"outside")
        for addition in ("\n[bad][ref]\n[ref]: ../outside.png\n",
                         '\n<img src="../outside.png">\n',
                         "\n<img src=../outside.png>\n",
                         "\n[bad](%2e%2e/outside.png)\n"):
            with self.subTest(addition=addition):
                (self.post / "README.md").write_text(baseline + addition, encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("local link", result.stderr)
        link = self.post / "assets" / "images" / "escape.png"
        link.symlink_to(outside)
        (self.post / "README.md").write_text(baseline + "\n![bad](assets/images/escape.png)\n", encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("escapes", result.stderr)

    def test_rejects_backslash_and_html_entity_traversal_links(self):
        baseline = (self.post / "README.md").read_text(encoding="utf-8")
        # Lexical same-name files must not turn traversal spellings into valid links.
        (self.post / "..\\outside.png").write_bytes(b"decoy")
        (self.post / "&period;&period;").mkdir()
        (self.post / "&period;&period;" / "outside.png").write_bytes(b"decoy")
        additions = (
            "\n![bad](..\\outside.png)\n",
            "\n[bad][ref]\n[ref]: &period;&period;/outside.png\n",
            '\n<img src="&period;&period;/outside.png">\n',
        )
        for addition in additions:
            with self.subTest(addition=addition):
                (self.post / "README.md").write_text(baseline + addition, encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("local link", result.stderr)

    def test_rejects_unresolved_reference_link_usage(self):
        path = self.post / "README.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n[missing][undefined]\n", encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("undefined reference link", result.stderr)

    def test_validates_assets_hash_allowlist_and_public_safety(self):
        image = self.post / "assets" / "images" / "result.png"
        image.write_bytes(b"tampered")
        self.assertIn("SHA-256", self.run_validator().stderr)
        image.write_bytes(b"image")
        extra = self.post / "assets" / "code" / "extra.txt"
        extra.parent.mkdir(parents=True)
        extra.write_text("extra", encoding="utf-8")
        self.assertIn("undeclared", self.run_validator().stderr)
        self.brief["media"].append({"destination": "assets/code/extra.txt", "public_safe": True,
                                    "sha256": hashlib.sha256(extra.read_bytes()).hexdigest()})
        extra.write_text("Authorization: Bearer abcdefghijklmnop", encoding="utf-8")
        self.brief["media"][-1]["sha256"] = hashlib.sha256(extra.read_bytes()).hexdigest()
        self.assertIn("public safety", self.run_validator().stderr)

    def test_reads_declared_media_once_for_hash_and_safety_scan(self):
        code = self.post / "assets" / "code" / "run.log"
        code.parent.mkdir(parents=True)
        code.write_text("public output\n", encoding="utf-8")
        self.brief["media"].append({
            "destination": "assets/code/run.log", "public_safe": True,
            "sha256": hashlib.sha256(code.read_bytes()).hexdigest(),
        })
        with mock.patch.object(
                validator, "read_immutable_bytes",
                side_effect=lambda path: path.read_bytes()) as read_once:
            errors, _, _, _ = validator.validate(self.post, self.brief, False)
        self.assertEqual(errors, [])
        paths = [call.args[0] for call in read_once.call_args_list]
        self.assertEqual(paths.count(code), 1)

    def test_rejects_malformed_brief(self):
        baseline = json.loads(json.dumps(self.brief))
        candidates = []
        candidate = json.loads(json.dumps(baseline)); candidate["schema_version"] = 2; candidates.append(candidate)
        candidate = json.loads(json.dumps(baseline)); candidate["claims"].append(candidate["claims"][0]); candidates.append(candidate)
        candidate = json.loads(json.dumps(baseline)); del candidate["claims"][0]["scope"]; candidates.append(candidate)
        candidate = json.loads(json.dumps(baseline)); candidate["claims"][0]["value_aliases"] = ["   "]; candidates.append(candidate)
        candidate = json.loads(json.dumps(baseline)); candidate["claims"][0]["value"] = ""; candidates.append(candidate)
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                self.brief = candidate
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("brief", result.stderr)

    def test_rejects_nonfinite_json_in_brief(self):
        self.brief["claims"][0]["value"] = float("inf")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non-finite", result.stderr)

    def test_claim_coverage_is_separate_per_language_section(self):
        path = self.post / "README.md"
        path.write_text(path.read_text(encoding="utf-8").replace(
            "The result was 1.5 seconds. <!-- claim: C1 -->",
            "The result was recorded. <!-- claim: C1 -->"), encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("English", result.stderr)

    def test_rejects_metadata_mismatch_and_wrong_directory_shape(self):
        path = self.post / "meta.toml"
        path.write_text(path.read_text(encoding="utf-8").replace('["ROCm", "VLA"]', '["VLA", "ROCm"]'), encoding="utf-8")
        self.assertIn("tags", self.run_validator().stderr)
        path.write_text(path.read_text(encoding="utf-8").replace('["VLA", "ROCm"]', '["ROCm", "VLA"]'), encoding="utf-8")
        wrong = self.root / "Wrong" / "example-post"
        wrong.parent.mkdir(); self.post.rename(wrong); self.post = wrong
        self.assertIn("category", self.run_validator().stderr)

    def test_rejects_metadata_wrong_exact_types_including_publish_zero(self):
        baseline = (self.post / "meta.toml").read_text(encoding="utf-8")
        replacements = (
            ('publish = false', 'publish = 0'),
            ('author = "Example Author"', 'author = 7'),
            ('slug = "example-post"', 'slug = 7'),
            ('title_en = "Example Title"', 'title_en = false'),
        )
        for old, new in replacements:
            with self.subTest(new=new):
                (self.post / "meta.toml").write_text(baseline.replace(old, new), encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("invalid meta.toml", result.stderr)

    def test_external_links_are_reported_checked_and_required_for_release(self):
        url = "https://example.com/public"
        path = self.post / "README.md"
        path.write_text(path.read_text(encoding="utf-8") + f"\n[public]({url})\n", encoding="utf-8")
        draft = self.run_validator()
        self.assertEqual(draft.returncode, 0, draft.stderr)
        self.assertEqual(json.loads(self.report.read_text())["external_links"], "skipped")
        self.write_valid_post(publish=True)
        path.write_text(path.read_text(encoding="utf-8") + f"\n[public]({url})\n", encoding="utf-8")
        release = self.run_validator("--require-publish")
        self.assertNotEqual(release.returncode, 0)
        self.assertIn("--check-external", release.stderr)

    def test_rejects_non_public_external_targets_and_redirects_without_requesting(self):
        blocked = ("127.0.0.1", "10.0.0.1", "169.254.1.1", "224.0.0.1",
                   "192.0.2.1", "0.0.0.0", "::1")
        for address in blocked:
            with self.subTest(address=address):
                resolver = mock.Mock(return_value=[(2, 1, 6, "", (address, 443))])
                with self.assertRaisesRegex(ValueError, "non-public"):
                    validator.ensure_public_http_url("https://example.test/path", resolver=resolver)
        mixed = mock.Mock(return_value=[
            (2, 1, 6, "", ("93.184.216.34", 443)),
            (2, 1, 6, "", ("10.0.0.1", 443)),
        ])
        with self.assertRaisesRegex(ValueError, "non-public"):
            validator.ensure_public_http_url("https://example.test/path", resolver=mixed)
        opener_factory = mock.Mock()
        failure = validator.check_external_url(
            "https://private.test/path", 1.0,
            resolver=mock.Mock(return_value=[(2, 1, 6, "", ("10.0.0.1", 443))]),
            opener_factory=opener_factory,
        )
        self.assertIn("non-public", failure)
        opener_factory.assert_not_called()
        resolver = mock.Mock(return_value=[(2, 1, 6, "", ("10.0.0.1", 443))])
        handler = validator.PublicOnlyRedirectHandler(resolver=resolver)
        with self.assertRaisesRegex(ValueError, "non-public"):
            handler.redirect_request(mock.Mock(full_url="https://public.test"), None, 302, "Found", {}, "http://private.test/")

    def test_checks_markdown_autolinks_and_reports_none_without_urls(self):
        errors, _, _, status = validator.validate(self.post, self.brief, False, check_external=True)
        self.assertEqual(errors, [])
        self.assertEqual(status, "none")
        path = self.post / "README.md"
        path.write_text(path.read_text(encoding="utf-8") + "\n<https://example.com/health>\n", encoding="utf-8")
        with mock.patch.object(validator, "check_external_url", return_value=None) as check:
            errors, _, _, status = validator.validate(self.post, self.brief, False, check_external=True)
        self.assertEqual(errors, [])
        self.assertEqual(status, "checked")
        check.assert_called_once_with("https://example.com/health", 5.0)
        with mock.patch.object(validator, "check_external_url", return_value="unreachable"):
            errors, _, _, status = validator.validate(self.post, self.brief, False, check_external=True)
        self.assertEqual(status, "failed")
        self.assertTrue(any("unreachable" in error for error in errors))
        self.write_valid_post(publish=True)
        path.write_text(path.read_text(encoding="utf-8") + "\n<https://example.com/health>\n", encoding="utf-8")
        with mock.patch.object(validator, "check_external_url", return_value="unreachable"):
            errors, _, _, status = validator.validate(self.post, self.brief, True, check_external=True)
        self.assertEqual(status, "failed")
        self.assertTrue(any("unreachable" in error for error in errors))
        errors, _, _, _ = validator.validate(self.post, self.brief, True, check_external=False)
        self.assertTrue(any("--check-external" in error for error in errors))

    def test_rejects_external_markdown_and_html_media_but_allows_cta_links(self):
        baseline = (self.post / "README.md").read_text(encoding="utf-8")
        additions = (
            "\n![remote](https://example.com/image.png)\n",
            "\n![remote](//example.com/image.png)\n",
            "\n![inline](data:image/svg+xml,%3Csvg%3E%3C/svg%3E)\n",
            "\n![remote][img]\n[img]: https://example.com/image.png\n",
            '\n<img src="https://example.com/image.png">\n',
            '\n<img srcset="https://example.com/a.png 1x, https://example.com/b.png 2x">\n',
            '\n<video src="https://example.com/video.mp4"></video>\n',
            '\n<video poster="https://example.com/poster.jpg"></video>\n',
            '\n<svg><image href="https://example.com/tracker.png"></image></svg>\n',
        )
        for addition in additions:
            with self.subTest(addition=addition):
                (self.post / "README.md").write_text(baseline + addition, encoding="utf-8")
                result = self.run_validator()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("external media", result.stderr)
        (self.post / "README.md").write_text(
            baseline + "\n[CTA](https://example.com/docs)\n", encoding="utf-8")
        self.assertEqual(self.run_validator().returncode, 0)

    def test_scheme_relative_cta_is_external_and_local_media_must_be_declared(self):
        path = self.post / "README.md"
        baseline = path.read_text(encoding="utf-8")
        path.write_text(baseline + "\n[public](//example.com/docs)\n", encoding="utf-8")
        result = self.run_validator()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.report.read_text())["external_links"], "skipped")

        path.write_text(baseline + "\n![not-an-asset](README.md)\n", encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("declared asset", result.stderr)

    def test_requires_actual_mutual_markdown_links(self):
        path = self.post / "README.md"
        text = path.read_text(encoding="utf-8").replace(
            "[README-details.md](README-details.md)", "`README-details.md`")
        path.write_text(text, encoding="utf-8")
        result = self.run_validator()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must link", result.stderr)


if __name__ == "__main__":
    unittest.main()
