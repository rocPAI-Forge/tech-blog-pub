import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "build_article_brief.py"
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
import build_article_brief as builder


class BuildArticleBriefTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "project.md").write_text("# Public project\n", encoding="utf-8")
        (self.root / "raw.md").write_text("public raw record\n", encoding="utf-8")
        self.evidence = self.root / "evidence.json"
        self.evidence.write_text(json.dumps({"result": {"seconds": 1.5}}), encoding="utf-8")
        media = self.root / "media.bin"
        media.write_bytes(b"public-media")
        self.manifest = {
            "schema_version": 1,
            "article": {
                "category": "PhysicalAI",
                "slug": "example-post",
                "date": "2026-11-30",
                "tags": ["ROCm", "VLA"],
                "title_zh": "示例标题",
                "title_en": "Example Title",
                "author": "Example Author",
                "audience": ["engineers"],
                "publish": False,
            },
            "sources": {
                "project_page": "project.md",
                "evidence_json": "evidence.json",
                "raw_record": "raw.md",
            },
            "claims": [{
                "id": "C1",
                "pointer": "/result/seconds",
                "expected": 1.5,
                "scope": "single run",
                "unit": "seconds",
                "hardware": "example accelerator",
                "runtime": "example runtime",
                "caveat": "not a benchmark",
                "required_in": ["README.md", "README-details.md"],
                "value_aliases": ["1.500 s"],
            }],
            "story": {
                "problem": "Qualify one path.",
                "result": "The path passed.",
                "boundary": "No broader comparison.",
                "rejected_claims": ["Fastest implementation."],
            },
            "media": [{
                "source": "media.bin",
                "destination": "assets/images/result.bin",
                "public_safe": True,
                "sha256": hashlib.sha256(b"public-media").hexdigest(),
            }],
        }
        self.manifest_path = self.root / "manifest.json"
        self.out = self.root / "brief.json"

    def tearDown(self):
        self.tmp.cleanup()

    def run_builder(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--manifest", str(self.manifest_path),
             "--wiki-root", str(self.root), "--out", str(self.out)],
            text=True, capture_output=True,
        )

    def test_builds_deterministic_public_brief(self):
        first = self.run_builder()
        self.assertEqual(first.returncode, 0, first.stderr)
        first_bytes = self.out.read_bytes()
        second = self.run_builder()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first_bytes, self.out.read_bytes())
        brief = json.loads(first_bytes)
        self.assertEqual(brief["claims"][0]["value"], 1.5)
        self.assertEqual(brief["media"][0]["destination"], "assets/images/result.bin")
        self.assertNotIn(str(self.root), first_bytes.decode())
        self.assertEqual(set(brief["source_sha256"]), {"project_page", "evidence_json", "raw_record"})

    def test_reads_each_source_and_media_file_once_for_scan_parse_and_hash(self):
        self.manifest_path.write_text(json.dumps(self.manifest), encoding="utf-8")
        with mock.patch.object(
                builder, "read_immutable_bytes",
                side_effect=lambda path: path.read_bytes()) as read_once:
            brief = builder.build(self.manifest_path, self.root)
        self.assertEqual(brief["claims"][0]["value"], 1.5)
        paths = [call.args[0] for call in read_once.call_args_list]
        for name in ("project.md", "evidence.json", "raw.md", "media.bin"):
            self.assertEqual(paths.count(self.root / name), 1, name)

    def test_rejects_source_path_outside_wiki_root(self):
        self.manifest["sources"]["raw_record"] = "../escaped.md"
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("safe repo-relative path", result.stderr)

    def test_rejects_invalid_manifest_identity_or_publish_state(self):
        baseline = json.loads(json.dumps(self.manifest))
        for mutate in (
            lambda m: m.update(schema_version=2),
            lambda m: m["article"].update(slug="Not Safe"),
            lambda m: m["article"].update(publish="yes"),
            lambda m: m["article"].update(audience=[]),
        ):
            with self.subTest(mutate=mutate):
                candidate = json.loads(json.dumps(baseline))
                mutate(candidate)
                self.manifest = candidate
                result = self.run_builder()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("manifest", result.stderr)

    def test_rejects_unresolved_pointer_or_expected_mismatch(self):
        baseline = json.loads(json.dumps(self.manifest))
        for pointer, expected in (("/missing", 1.5), ("/result/seconds", 99)):
            with self.subTest(pointer=pointer, expected=expected):
                self.manifest = json.loads(json.dumps(baseline))
                self.manifest["claims"][0].update(pointer=pointer, expected=expected)
                result = self.run_builder()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("claim C1", result.stderr)

    def test_rejects_duplicate_or_incomplete_claims_and_story(self):
        baseline = json.loads(json.dumps(self.manifest))
        candidates = []
        duplicate = json.loads(json.dumps(baseline))
        duplicate["claims"].append(json.loads(json.dumps(duplicate["claims"][0])))
        candidates.append(duplicate)
        incomplete = json.loads(json.dumps(baseline))
        del incomplete["claims"][0]["hardware"]
        candidates.append(incomplete)
        no_boundary = json.loads(json.dumps(baseline))
        del no_boundary["story"]["boundary"]
        candidates.append(no_boundary)
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                self.manifest = candidate
                result = self.run_builder()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("manifest", result.stderr)

    def test_rejects_unsafe_missing_or_hash_mismatched_media(self):
        baseline = json.loads(json.dumps(self.manifest))
        changes = (
            {"source": "../escaped.bin"},
            {"source": "missing.bin"},
            {"destination": "../result.bin"},
            {"destination": "assets/other/result.bin"},
            {"public_safe": False},
            {"sha256": "0" * 64},
        )
        for change in changes:
            with self.subTest(change=change):
                self.manifest = json.loads(json.dumps(baseline))
                self.manifest["media"][0].update(change)
                result = self.run_builder()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("media", result.stderr)

    def test_rejects_secret_keys_or_content(self):
        self.manifest["api_token"] = "«redacted:github_pat_…»"
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsafe secret", result.stderr)

        del self.manifest["api_token"]
        (self.root / "raw.md").write_text("password=hunter2", encoding="utf-8")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsafe secret", result.stderr)

    def test_allows_noncredential_token_metrics(self):
        (self.root / "raw.md").write_text(
            "output token: 13\ntoken count = 256\ntokenizer: example\n",
            encoding="utf-8",
        )
        result = self.run_builder()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_decoded_selected_secret_but_allows_unselected_local_path(self):
        self.evidence.write_text('{"result":{"seconds":"password\\u003dhunter2"}}', encoding="utf-8")
        self.manifest["claims"][0].pop("expected")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsafe", result.stderr)
        self.evidence.write_text(json.dumps({"result": {"seconds": 1.5}, "raw": "/data/run/output"}), encoding="utf-8")
        result = self.run_builder()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_credential_forms_but_allows_benign_secret_phrase(self):
        baseline = json.loads(json.dumps(self.manifest))
        for unsafe in ("Authorization: Bearer abcdefghijklmnop",
                       "AWS_SECRET_ACCESS_KEY=abcdefghijklmnopqrstuvwxyz0123456789ABCD",
                       "private_token=abcdefghijklmnop", "api_token: abcdefghijklmnop"):
            with self.subTest(unsafe=unsafe):
                self.manifest = json.loads(json.dumps(baseline))
                self.manifest["story"]["result"] = unsafe
                self.assertNotEqual(self.run_builder().returncode, 0)
        self.manifest = json.loads(json.dumps(baseline))
        self.manifest["story"]["result"] = "The secret = sauce is reproducibility."
        self.assertEqual(self.run_builder().returncode, 0)

    def test_rejects_strictly_invalid_json_pointers(self):
        baseline = json.loads(json.dumps(self.manifest))
        for pointer in ("/result/~2bad", "/result/seconds~", "/items/-1", "/items/01", "result/seconds"):
            with self.subTest(pointer=pointer):
                self.manifest = json.loads(json.dumps(baseline))
                self.manifest["claims"][0]["pointer"] = pointer
                self.manifest["claims"][0].pop("expected")
                self.evidence.write_text(json.dumps({"result": {"seconds": 1.5}, "items": [1, 2]}), encoding="utf-8")
                result = self.run_builder()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("pointer", result.stderr)

    def test_expected_comparison_is_exact_json_type(self):
        self.evidence.write_text(json.dumps({"result": {"seconds": True}}), encoding="utf-8")
        self.manifest["claims"][0]["expected"] = 1
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected value", result.stderr)

    def test_rejects_nonfinite_json_in_manifest_and_evidence(self):
        self.manifest["claims"][0]["expected"] = float("nan")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non-finite", result.stderr)
        self.manifest["claims"][0]["expected"] = 1.5
        self.evidence.write_text('{"result":{"seconds":Infinity}}', encoding="utf-8")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non-finite", result.stderr)

    def test_rejects_duplicate_required_in_tags_and_media_destinations(self):
        baseline = json.loads(json.dumps(self.manifest))
        candidates = []
        candidate = json.loads(json.dumps(baseline)); candidate["claims"][0]["required_in"] = ["README.md", "README.md"]; candidates.append(candidate)
        candidate = json.loads(json.dumps(baseline)); candidate["article"]["tags"] = ["ROCm", "ROCm"]; candidates.append(candidate)
        candidate = json.loads(json.dumps(baseline)); candidate["media"].append(json.loads(json.dumps(candidate["media"][0]))); candidates.append(candidate)
        for candidate in candidates:
            with self.subTest(candidate=candidate):
                self.manifest = candidate
                self.assertNotEqual(self.run_builder().returncode, 0)

    def test_rejects_invalid_calendar_date(self):
        for date in ("2026-02-30", "30-11-2026"):
            with self.subTest(date=date):
                self.manifest["article"]["date"] = date
                self.assertNotEqual(self.run_builder().returncode, 0)

    def test_can_build_reviewed_release_brief_with_publish_true(self):
        self.manifest["article"]["publish"] = True
        result = self.run_builder()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIs(json.loads(self.out.read_text())["article"]["publish"], True)

    def test_rejects_wrong_source_contract_or_selected_local_path(self):
        self.manifest["sources"]["extra"] = "raw.md"
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("source contract", result.stderr)

        del self.manifest["sources"]["extra"]
        self.evidence.write_text(json.dumps({"result": {"seconds": "/data/private/result"}}), encoding="utf-8")
        self.manifest["claims"][0].pop("expected")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("local absolute path", result.stderr)

    def test_rejects_claim_that_selects_an_evidence_object(self):
        self.manifest["claims"][0]["pointer"] = "/result"
        self.manifest["claims"][0].pop("expected")
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scalar", result.stderr)

    def test_rejects_unexpected_manifest_fields(self):
        self.manifest["article"]["internal_note"] = "do not copy"
        result = self.run_builder()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unexpected", result.stderr)


if __name__ == "__main__":
    unittest.main()
