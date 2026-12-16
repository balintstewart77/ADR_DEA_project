import json
import hashlib
import difflib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from analysis.refresh_pipeline import (
    build_ingest_revision_comparison,
    build_nominal_release_comparison,
    build_raw_register_diff,
    build_register_diff,
    build_snapshot_comparison,
    diff_markdown,
    load_cleaned_snapshot,
    review_required_markdown,
    run_gates,
)
import analysis.refresh_pipeline as refresh_pipeline
from analysis.register_manifest import load_manifest
from analysis.register_cleaning import clean_register_dataframe
from analysis.derive_register_properties import (
    build_indexes,
    derive_properties,
    load_reference,
    parse_register_entities,
)
from scrape.fetch_register import xlsx_to_dataframe
from dashboard.config import ReleasePointerError, _load_release_pointers


def _register(rows: list[dict]) -> pd.DataFrame:
    base = {
        "Record ID": "",
        "Title": "",
        "Datasets Used": "",
        "Researchers": "",
        "Secure Research Service": "",
    }
    return pd.DataFrame([{**base, **row} for row in rows])


class BuildRegisterDiffTest(unittest.TestCase):
    def test_added_removed_and_changed_projects(self):
        old = _register([
            {"Record ID": "2024/001", "Title": "Kept unchanged"},
            {"Record ID": "2024/002", "Title": "Gets retitled"},
            {"Record ID": "2024/003", "Title": "Gets removed"},
        ])
        new = _register([
            {"Record ID": "2024/001", "Title": "Kept unchanged"},
            {"Record ID": "2024/002", "Title": "Was retitled"},
            {"Record ID": "2026/001", "Title": "Brand new"},
        ])

        diff = build_register_diff(old, new)

        self.assertEqual([e["record_id"] for e in diff["added"]], ["2026/001"])
        self.assertEqual([e["record_id"] for e in diff["removed"]], ["2024/003"])
        self.assertEqual(
            [(e["record_id"], e["fields"]) for e in diff["changed"]],
            [("2024/002", ["Title"])],
        )
        self.assertEqual(diff["old_rows"], 3)
        self.assertEqual(diff["new_rows"], 3)

    def test_whitespace_and_case_changes_are_not_content_changes(self):
        old = _register([
            {"Record ID": "2024/001", "Title": "A  Study of\nWages",
             "Datasets Used": "ASHE"},
        ])
        new = _register([
            {"Record ID": "2024/001", "Title": "a study of wages",
             "Datasets Used": "ASHE"},
        ])
        diff = build_register_diff(old, new)
        self.assertEqual(diff["changed"], [])

    def test_changed_reports_each_differing_field(self):
        old = _register([
            {"Record ID": "2024/001", "Title": "Same title",
             "Datasets Used": "ASHE", "Researchers": "A. Smith"},
        ])
        new = _register([
            {"Record ID": "2024/001", "Title": "Same title",
             "Datasets Used": "ASHE; LEO", "Researchers": "B. Jones"},
        ])
        diff = build_register_diff(old, new)
        self.assertEqual(len(diff["changed"]), 1)
        self.assertEqual(diff["changed"][0]["fields"], ["Datasets Used", "Researchers"])

    def test_diff_markdown_lists_each_section(self):
        old = _register([{"Record ID": "2024/003", "Title": "Gets removed"}])
        new = _register([{"Record ID": "2026/001", "Title": "Brand new"}])
        text = diff_markdown(build_register_diff(old, new), "20260101", "20260201")
        self.assertIn("# Register diff: 20260101 -> 20260201", text)
        self.assertIn("- `2026/001` Brand new", text)
        self.assertIn("- `2024/003` Gets removed", text)


class VerifiedRepublicationComparisonTest(unittest.TestCase):
    ORIGINAL_RAW = "4f3851544846059c15b4df4dadc63b33079ca47a07e4eae41e98d5ddb3e452a3"
    ORIGINAL = "abd65ff9d8a5a521a83b5a8cd62eac2808fc330eda9f3f012751ad364f5c9d5d"
    REVISED_RAW = "33c8ba2abd2085a28b2e5ca5ba2913398c6edb96f59f31331e5c125c96661014"
    REVISED = "918117144c4b01908dfdefc411c2baef81431cf3f0dd42d0c20a1b7d9e942acd"
    MARCH_RAW = "cd4b11a055280d3ed8848a7222077c8f2bfe6f6bfa010febdf8839b971065672"
    MARCH = "56d148ea3e17cb8fdbe21fb6b70636dbf91c2642e9282e51c85932dd6ade5aac"

    @classmethod
    def setUpClass(cls):
        cls.manifest = load_manifest()

        def historical_snapshot(raw_hash: str, csv_hash: str) -> dict:
            matches = [
                item
                for item in cls.manifest["content_snapshots"]
                if item.get("raw_xlsx_sha256") == raw_hash
                and item.get("canonical_csv_sha256") == csv_hash
            ]
            if len(matches) != 1:
                raise AssertionError(
                    "Expected exactly one immutable historical snapshot for "
                    f"raw {raw_hash} / canonical {csv_hash}; found {len(matches)}"
                )
            return matches[0]

        # These are historical regression fixtures. Never infer either side
        # from current_latest_revision or the append order of the manifest.
        cls.march_snapshot = historical_snapshot(cls.MARCH_RAW, cls.MARCH)
        cls.original_snapshot = historical_snapshot(cls.ORIGINAL_RAW, cls.ORIGINAL)
        cls.revised_snapshot = historical_snapshot(cls.REVISED_RAW, cls.REVISED)
        cls.ingest = build_snapshot_comparison(
            cls.original_snapshot,
            cls.revised_snapshot,
            kind="historical_june_republication",
            meaning="Explicit original and verified republished June 2026 fixtures.",
        )
        cls.nominal = build_snapshot_comparison(
            cls.march_snapshot,
            cls.revised_snapshot,
            kind="historical_march_to_june",
            meaning="Explicit March 2026 and verified republished June 2026 fixtures.",
        )

    def test_june_republication_uses_explicit_historical_source_identities(self):
        self.assertEqual(self.ingest["baseline"]["raw_xlsx_sha256"], self.ORIGINAL_RAW)
        self.assertEqual(self.ingest["baseline"]["canonical_csv_sha256"], self.ORIGINAL)
        self.assertEqual(self.ingest["target"]["raw_xlsx_sha256"], self.REVISED_RAW)
        self.assertEqual(self.ingest["target"]["canonical_csv_sha256"], self.REVISED)
        self.assertEqual(
            self.ingest["baseline"]["nominal_source_date"],
            self.ingest["target"]["nominal_source_date"],
        )

    def test_raw_revision_is_zero_zero_one_researchers(self):
        diff = self.ingest["raw_diff"]
        self.assertEqual((len(diff["added"]), len(diff["removed"]), len(diff["changed"])), (0, 0, 1))
        self.assertEqual(diff["changed"], [{"project_id": "2023/126", "fields": ["Researchers"]}])

    def test_cleaned_revision_has_no_analytical_change(self):
        diff = self.ingest["cleaned_diff"]
        self.assertEqual((len(diff["added"]), len(diff["removed"]), len(diff["changed"])), (0, 0, 0))
        self.assertEqual(self.ingest["analytical_impact"], "none")

    def test_nominal_release_comparison_remains_separate_march_to_june(self):
        self.assertEqual(self.nominal["baseline"]["nominal_source_date"], "2026-03-25")
        self.assertEqual(self.nominal["target"]["nominal_source_date"], "2026-06-01")
        self.assertNotEqual(
            self.nominal["baseline"]["snapshot_id"], self.ingest["baseline"]["snapshot_id"]
        )
        diff = self.nominal["cleaned_diff"]
        self.assertEqual((len(diff["added"]), len(diff["removed"]), len(diff["changed"])), (38, 1, 1))

    def test_original_and_revised_cleaned_outputs_are_identical_and_exclude_target(self):
        original = load_cleaned_snapshot(self.original_snapshot["snapshot_id"])
        revised = load_cleaned_snapshot(self.revised_snapshot["snapshot_id"])
        pd.testing.assert_frame_equal(original, revised, check_exact=True)
        self.assertEqual(len(original), 1308)
        self.assertNotIn("2023/126", set(original["Project ID"].astype(str)))

    def test_workbook_reclean_and_deterministic_serializations_are_byte_identical(self):
        root = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
        cleaned = []
        with tempfile.TemporaryDirectory() as tmp:
            for label, snapshot in (
                ("original", self.original_snapshot),
                ("revised", self.revised_snapshot),
            ):
                xlsx_path = os.path.join(
                    root, "data", *snapshot["raw_xlsx_path"].split("/")
                )
                raw = xlsx_to_dataframe(open(xlsx_path, "rb").read())
                frame, _stats = clean_register_dataframe(
                    raw,
                    output_dir=os.path.join(tmp, label),
                    include_quarter_date=True,
                    verbose=False,
                )
                cleaned.append(frame)
        clean_bytes = [
            frame.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")
            for frame in cleaned
        ]
        self.assertEqual(clean_bytes[0], clean_bytes[1])
        # Updated for the "Understanding Society:" parser rule: 2021/178's
        # merged duplicate now keeps its Understanding Society line in source
        # order instead of appending it as a parser-dropped line.
        self.assertEqual(
            hashlib.sha256(clean_bytes[0]).hexdigest(),
            "5919a837e4c991b07882dd5082e6665b2aa9de31a7b06d57d37723c421e5bf87",
        )

        indexes = build_indexes(load_reference())
        properties = []
        for frame in cleaned:
            datasets, institutions = parse_register_entities(frame)
            properties.append(derive_properties(frame, datasets, institutions, indexes))
        property_bytes = [
            frame.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")
            for frame in properties
        ]
        self.assertEqual(property_bytes[0], property_bytes[1])
        # Updated as the deterministic rules and reference changed:
        # Understanding Society restored for 2021/142, 2021/178 and 2025/085;
        # RAPID, CGIAD and 2026/014's repaired names reaching the facets;
        # RAPID and CGIAD entering the reference dataset layer; then CGIAD
        # admitted as a linked product, which gives 2025/014 within-domain
        # linkage. Admitting RAPID did not move this hash - its projects are
        # all 2026 and absent from these older republication snapshots.
        self.assertEqual(
            hashlib.sha256(property_bytes[0]).hexdigest(),
            "02f860679b632a026a2610e96de62bd8e1771b53e137a8531c9f66a510056e8a",
        )

    def test_csv_physical_diff_is_one_deleted_two_added_without_encoding_churn(self):
        root = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
        original_path = os.path.join(
            root, "data", *self.original_snapshot["canonical_csv_path"].split("/")
        )
        revised_path = os.path.join(
            root, "data", *self.revised_snapshot["canonical_csv_path"].split("/")
        )
        original = open(original_path, "rb").read().replace(b"\r\n", b"\n")
        revised = open(revised_path, "rb").read().replace(b"\r\n", b"\n")
        self.assertTrue(original.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(revised.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", original)
        self.assertNotIn(b"\r\n", revised)
        changes = list(difflib.ndiff(
            original.decode("utf-8-sig").splitlines(),
            revised.decode("utf-8-sig").splitlines(),
        ))
        self.assertEqual(sum(line.startswith("- ") for line in changes), 1)
        self.assertEqual(sum(line.startswith("+ ") for line in changes), 2)


class ReviewRequiredMarkdownTest(unittest.TestCase):
    def test_lists_unmatched_names_by_mention_count(self):
        coverage = {
            "dataset_mentions_matched": 10,
            "dataset_mentions_total": 12,
            "organisation_mentions_matched": 5,
            "organisation_mentions_total": 6,
            "dataset_unmatched_counts": {"Mystery Dataset": 2},
            "organisation_unmatched_counts": {"Anna Freud Centre": 1},
        }
        text = review_required_markdown(coverage)
        self.assertIn("- Dataset mentions matched: 10/12", text)
        self.assertIn("- Mystery Dataset (2 mentions)", text)
        self.assertIn("- Anna Freud Centre (1 mention)", text)

    def test_known_unclassifiable_residuals_are_excluded_from_action_list(self):
        coverage = {
            "dataset_mentions_matched": 12,
            "dataset_mentions_total": 12,
            "organisation_mentions_matched": 4,
            "organisation_mentions_total": 6,
            "dataset_unmatched_counts": {},
            "organisation_unmatched_counts": {
                "Calver Pang": 1,
                "Genuinely New Org": 1,
            },
        }
        text = review_required_markdown(coverage, {"Calver Pang", "OREC"})
        self.assertIn("- Known residuals (adjudicated unclassifiable, no action): 1", text)
        self.assertIn("- Genuinely New Org (1 mention)", text)
        self.assertNotIn("- Calver Pang", text)

    def test_empty_queues_render_none(self):
        coverage = {
            "dataset_mentions_matched": 12,
            "dataset_mentions_total": 12,
            "organisation_mentions_matched": 6,
            "organisation_mentions_total": 6,
            "dataset_unmatched_counts": {},
            "organisation_unmatched_counts": {},
        }
        text = review_required_markdown(coverage)
        self.assertEqual(text.count("- (none)"), 2)


class RunGatesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name

    def _write_ids_csv(self, name: str, record_ids: list[str]) -> str:
        path = os.path.join(self.tmp, name)
        pd.DataFrame({"Record ID": record_ids}).to_csv(
            path, index=False, encoding="utf-8-sig"
        )
        return path

    def test_passes_when_record_id_sets_match(self):
        register = _register([
            {"Record ID": "2024/001"}, {"Record ID": "2024/002"},
        ])
        properties = self._write_ids_csv("props.csv", ["2024/002", "2024/001"])
        classifications = self._write_ids_csv("class.csv", ["2024/001", "2024/002"])
        self.assertEqual(run_gates(register, properties, classifications), [])

    def test_flags_properties_mismatch(self):
        register = _register([
            {"Record ID": "2024/001"}, {"Record ID": "2024/002"},
        ])
        properties = self._write_ids_csv("props.csv", ["2024/001", "2024/999"])
        problems = run_gates(register, properties)
        self.assertEqual(len(problems), 1)
        self.assertIn("register_properties", problems[0])
        self.assertIn("2024/002", problems[0])
        self.assertIn("2024/999", problems[0])

    def test_flags_missing_classifications(self):
        register = _register([
            {"Record ID": "2024/001"}, {"Record ID": "2024/002"},
        ])
        properties = self._write_ids_csv("props.csv", ["2024/001", "2024/002"])
        classifications = self._write_ids_csv("class.csv", ["2024/001"])
        problems = run_gates(register, properties, classifications)
        self.assertEqual(len(problems), 1)
        self.assertIn("layer_classifications is missing 1", problems[0])

    def test_classifications_not_checked_when_omitted(self):
        register = _register([{"Record ID": "2024/001"}])
        properties = self._write_ids_csv("props.csv", ["2024/001"])
        self.assertEqual(run_gates(register, properties), [])


class ReleasePointersTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name

    def _write_pointers(self, payload) -> str:
        path = os.path.join(self.tmp, "release_pointers.json")
        with open(path, "w", encoding="utf-8") as f:
            if isinstance(payload, str):
                f.write(payload)
            else:
                json.dump(payload, f)
        return path

    def test_valid_file_is_used(self):
        payload = {
            "classification_dir": "analysis/outputs_classified_20260601",
            "register_properties_csv": "analysis/outputs_deterministic_rc2/register_properties.csv",
        }
        self.assertEqual(_load_release_pointers(self._write_pointers(payload)), payload)

    # No fallback: each of these must stop the app rather than serve another run.
    def test_missing_file_raises(self):
        missing = os.path.join(self.tmp, "does_not_exist.json")
        with self.assertRaisesRegex(ReleasePointerError, "Cannot read"):
            _load_release_pointers(missing)

    def test_invalid_json_raises(self):
        with self.assertRaisesRegex(ReleasePointerError, "not valid JSON"):
            _load_release_pointers(self._write_pointers("{not json"))

    def test_missing_blank_or_non_string_values_raise(self):
        for payload, named in [
            ({"classification_dir": "analysis/outputs_classified_20260601"}, "register_properties_csv"),
            ({"classification_dir": "   ", "register_properties_csv": "x.csv"}, "classification_dir"),
            ({"classification_dir": "a", "register_properties_csv": 42}, "register_properties_csv"),
            (["not", "an", "object"], "JSON object"),
        ]:
            with self.subTest(payload=payload), self.assertRaisesRegex(ReleasePointerError, named):
                _load_release_pointers(self._write_pointers(payload))

    def test_committed_pointer_targets_exist(self):
        project_root = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..")
        )
        committed = os.path.join(project_root, "data", "release_pointers.json")
        pointers = _load_release_pointers(committed)
        classification_dir = os.path.join(
            project_root, *pointers["classification_dir"].split("/")
        )
        properties_csv = os.path.join(
            project_root, *pointers["register_properties_csv"].split("/")
        )
        self.assertTrue(os.path.isdir(classification_dir), classification_dir)
        self.assertTrue(
            os.path.isfile(
                os.path.join(classification_dir, "layer_classifications.csv")
            )
        )
        self.assertTrue(os.path.isfile(properties_csv), properties_csv)

    def test_committed_classification_release_matches_classifier_defaults(self):
        from analysis.llm_theme_analysis_v3 import MODEL, PROMPT_VERSION

        project_root = os.path.normpath(
            os.path.join(os.path.dirname(__file__), "..")
        )
        committed = os.path.join(project_root, "data", "release_pointers.json")
        pointers = _load_release_pointers(committed)
        classification_dir = os.path.join(
            project_root, *pointers["classification_dir"].split("/")
        )
        metadata_path = os.path.join(classification_dir, "run_metadata.json")
        with open(metadata_path, "r", encoding="utf-8") as f:
            metadata = json.load(f)

        self.assertEqual(metadata["model"], MODEL)
        self.assertEqual(metadata["prompt_version"], PROMPT_VERSION)
        self.assertEqual(metadata["taxonomy_version"], PROMPT_VERSION)


class UnchangedRefreshControlFlowTest(unittest.TestCase):
    def test_skip_fetch_force_classify_runs_post_merge_classification(self):
        register = _register([{"Record ID": "2024/001"}])
        coverage = {
            "dataset_mentions_matched": 0,
            "dataset_mentions_total": 0,
            "organisation_mentions_matched": 0,
            "organisation_mentions_total": 0,
            "dataset_unmatched_counts": {},
            "organisation_unmatched_counts": {},
        }
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            refresh_pipeline, "REFRESH_DIR", Path(tmp) / "reports"
        ), patch.object(
            refresh_pipeline, "load_cleaned_snapshot", return_value=register
        ), patch.object(
            refresh_pipeline, "build_ingest_revision_comparison", return_value=None
        ), patch.object(
            refresh_pipeline, "build_nominal_release_comparison", return_value=None
        ), patch.object(
            refresh_pipeline, "derive_run", return_value=(register, coverage)
        ), patch.object(
            refresh_pipeline, "classify_step", return_value=Path(tmp) / "classified"
        ) as classify, patch.object(
            refresh_pipeline, "run_gates", return_value=[]
        ), patch.object(
            refresh_pipeline, "record_analytical_state", return_value={
                "state": {"analytical_state_id": "sha256:" + "1" * 64},
                "created_state": False,
                "linked_source": False,
            }
        ), patch.object(
            refresh_pipeline, "_canonical_file_sha256", return_value="2" * 64
        ), patch.object(
            refresh_pipeline, "record_release_history"
        ) as record_history, patch.object(
            refresh_pipeline, "update_classification_pointer"
        ) as update_pointer, patch.object(
            refresh_pipeline, "_emit_workflow_outcome"
        ), patch(
            "sys.argv",
            ["refresh_pipeline", "--skip-fetch", "--force", "--classify"],
        ):
            self.assertEqual(refresh_pipeline.main(), 0)
        classify.assert_called_once()
        update_pointer.assert_called_once_with(Path(tmp) / "classified")
        record_history.assert_called_once()
        self.assertEqual(record_history.call_args.args[0], Path(tmp) / "classified")

    def test_unchanged_noop_exits_before_reports_even_when_forced(self):
        manifest = load_manifest()
        snapshot = manifest["pointers"]["current_latest_revision"]["snapshot_id"]
        result = {
            "status": "no-change",
            "outcome": "unchanged_noop",
            "snapshot_id": snapshot,
        }
        with tempfile.TemporaryDirectory() as tmp, patch(
            "fetch_register.run_fetch", return_value=result
        ), patch.object(
            refresh_pipeline, "REFRESH_DIR", Path(tmp) / "reports"
        ), patch.object(
            refresh_pipeline, "build_ingest_revision_comparison"
        ) as ingest, patch.object(
            refresh_pipeline, "build_nominal_release_comparison"
        ) as nominal, patch.object(
            refresh_pipeline, "_emit_workflow_outcome"
        ) as emit, patch(
            "sys.argv", ["refresh_pipeline", "--force"]
        ):
            self.assertEqual(refresh_pipeline.main(), 0)
            ingest.assert_not_called()
            nominal.assert_not_called()
            emit.assert_called_once_with("unchanged_noop")
            self.assertFalse((Path(tmp) / "reports").exists())

    def test_workflow_skips_version_branch_commit_and_pr_step_for_noop(self):
        workflow = Path(".github/workflows/register-refresh.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("id: refresh", workflow)
        guard = "if: steps.refresh.outputs.outcome != 'unchanged_noop'"
        self.assertEqual(workflow.count(guard), 2)
        self.assertIn("uses: peter-evans/create-pull-request@v6", workflow)
        self.assertIn(
            "analysis/outputs_deterministic_rc2/register_properties.csv", workflow
        )
        self.assertIn("analysis/outputs_deterministic_rc2/manifest.json", workflow)


if __name__ == "__main__":
    unittest.main()


class SeedCacheTest(unittest.TestCase):
    """Reusing a published release must not relabel its classifications. No API calls."""

    def setUp(self):
        self.settings = refresh_pipeline.requested_settings(None, None)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.seed_dir = root / "outputs_classified_previous"
        self.output_dir = root / "outputs_classified_new"
        self.seed_dir.mkdir()
        pd.DataFrame({
            "Record ID": ["2026/001", "2026/002"],
            "Title": ["School absence and attainment", "Firm productivity"],
            "Datasets Used": ["NPD", "ABS"],
            "substantive_domains": ["Education & Skills", "Business & Productivity"],
            "analytical_purpose": ["Exposure-Outcome Analysis", "Descriptive Measurement"],
            "cross_cutting_tags": ["", ""],
            "rationale": ["r1", "r2"],
        }).to_csv(self.seed_dir / "layer_classifications.csv", index=False, encoding="utf-8-sig")

    def _write_metadata(self, **overrides):
        metadata = {**self.settings, **overrides}
        (self.seed_dir / "run_metadata.json").write_text(json.dumps(metadata), encoding="utf-8")

    def _cache(self):
        return json.loads((self.output_dir / "llm_layer_cache.json").read_text(encoding="utf-8"))

    def test_matching_settings_seed_with_the_release_metadata(self):
        self._write_metadata()
        seed_csv = refresh_pipeline.seed_cache(
            self.output_dir, self.seed_dir, model=None, effort=None
        )
        self.assertEqual(seed_csv, self.seed_dir / "layer_classifications.csv")
        cache = self._cache()
        self.assertEqual(len(cache["entries"]), 2)
        for key, value in self.settings.items():
            self.assertEqual(cache["__meta__"][key], value)

    def test_changed_model_prompt_or_effort_is_refused(self):
        for key, value in (
            ("model", "some-other-model"),
            ("prompt_version", "dict-0.9"),
            ("effort", "low" if self.settings["effort"] != "low" else "high"),
            ("taxonomy_version", "dict-0.9"),
        ):
            with self.subTest(key=key):
                self._write_metadata(**{key: value})
                with self.assertRaisesRegex(refresh_pipeline.IncompatibleSeedError, key):
                    refresh_pipeline.seed_cache(
                        self.output_dir, self.seed_dir, model=None, effort=None
                    )
                self.assertFalse((self.output_dir / "llm_layer_cache.json").exists())

    def test_requesting_a_different_model_is_refused(self):
        self._write_metadata()
        with self.assertRaisesRegex(refresh_pipeline.IncompatibleSeedError, "full-reclassify"):
            refresh_pipeline.seed_cache(
                self.output_dir, self.seed_dir, model="some-other-model", effort=None
            )
        self.assertFalse((self.output_dir / "llm_layer_cache.json").exists())

    def test_changed_rendered_prompt_is_refused(self):
        self._write_metadata(prompt_sha256="0" * 64)
        with self.assertRaisesRegex(refresh_pipeline.IncompatibleSeedError, "rendered prompt"):
            refresh_pipeline.seed_cache(self.output_dir, self.seed_dir, model=None, effort=None)

    def test_destination_with_a_cache_is_refused(self):
        self._write_metadata()
        self.output_dir.mkdir()
        (self.output_dir / "llm_layer_cache.json").write_text("{}", encoding="utf-8")
        for full in (False, True):
            with self.subTest(full_reclassify=full), self.assertRaises(FileExistsError):
                refresh_pipeline.seed_cache(
                    self.output_dir, self.seed_dir, model=None, effort=None, full_reclassify=full
                )

    def test_full_reclassify_skips_seeding(self):
        self._write_metadata(model="some-other-model")
        seed_csv = refresh_pipeline.seed_cache(
            self.output_dir, self.seed_dir, model="new-model", effort=None, full_reclassify=True
        )
        self.assertIsNone(seed_csv)
        self.assertFalse((self.output_dir / "llm_layer_cache.json").exists())

    def test_release_without_metadata_cannot_seed(self):
        with self.assertRaises(FileNotFoundError):
            refresh_pipeline.seed_cache(self.output_dir, self.seed_dir, model=None, effort=None)

    def test_published_release_rebuilds_with_its_own_settings(self):
        from analysis.rebuild_llm_cache import published_classifications_csv, release_settings

        csv_path = published_classifications_csv()
        self.assertTrue(os.path.isfile(csv_path), csv_path)
        settings = release_settings(os.path.dirname(csv_path))
        self.assertEqual(set(settings), {"model", "prompt_version", "effort", "taxonomy_version"})


class ClassifyStepIsolationTest(unittest.TestCase):
    """A classification run never writes into the served release. No API calls."""

    VERSION = "20261130-b9bcc1a18bc4"

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.analysis_dir = Path(self._tmp.name)
        # The served release, with a compatible cache left in it as after a local run.
        self.served = self.analysis_dir / f"outputs_classified_{self.VERSION}"
        self.served.mkdir()
        pd.DataFrame({
            "Record ID": ["2026/001"], "Title": ["School absence"], "Datasets Used": ["NPD"],
            "substantive_domains": ["Education & Skills"],
            "analytical_purpose": ["Exposure-Outcome Analysis"],
            "cross_cutting_tags": [""], "rationale": ["r"],
        }).to_csv(self.served / "layer_classifications.csv", index=False, encoding="utf-8-sig")
        settings = refresh_pipeline.requested_settings(None, None)
        (self.served / "run_metadata.json").write_text(json.dumps(settings), encoding="utf-8")
        entries = refresh_pipeline.build_cache_entries(
            pd.read_csv(self.served / "layer_classifications.csv", encoding="utf-8-sig")
        )
        refresh_pipeline.write_cache(entries, str(self.served / "llm_layer_cache.json"), **settings)
        self.served_before = self._hashes(self.served)

    @staticmethod
    def _hashes(folder):
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}

    def _run(self, **kwargs):
        commands = []

        def fake_run(command, **_):
            commands.append(command)
            out = Path(command[command.index("--output-dir") + 1])
            # A broken classifier output, as a failed run might leave.
            (out / "layer_classifications.csv").write_text("not,valid\n", encoding="utf-8")

        with patch.object(refresh_pipeline, "ANALYSIS_DIR", self.analysis_dir), patch.object(
            refresh_pipeline, "_current_classification_dir", return_value=self.served
        ), patch.object(refresh_pipeline.subprocess, "run", side_effect=fake_run), patch.dict(
            os.environ, {"ANTHROPIC_API_KEY": "test-key-not-used"}
        ):
            output_dir = refresh_pipeline.classify_step(
                self.VERSION, model=None, effort=None, **kwargs
            )
        return output_dir, commands[0]

    def test_full_reclassify_starts_from_an_empty_new_directory(self):
        output_dir, command = self._run(full_reclassify=True)
        self.assertNotEqual(output_dir, self.served)
        self.assertEqual(output_dir.name, f"outputs_classified_{self.VERSION}-run2")
        self.assertFalse((output_dir / "llm_layer_cache.json").exists())
        self.assertIn(refresh_pipeline.FULL_RUN_TYPE, command)
        self.assertNotIn("--seed-classification-csv", command)
        self.assertEqual(self._hashes(self.served), self.served_before)

    def test_incremental_run_seeds_a_new_directory_and_leaves_the_release_alone(self):
        output_dir, command = self._run()
        self.assertNotEqual(output_dir, self.served)
        self.assertTrue((output_dir / "llm_layer_cache.json").exists())
        self.assertIn(refresh_pipeline.INCREMENTAL_RUN_TYPE, command)
        self.assertEqual(self._hashes(self.served), self.served_before)

    def test_each_run_gets_its_own_directory(self):
        first, _ = self._run()
        second, _ = self._run()
        self.assertEqual(
            [first.name, second.name],
            [f"outputs_classified_{self.VERSION}-run2", f"outputs_classified_{self.VERSION}-run3"],
        )


class ReleaseHistoryTest(unittest.TestCase):
    def test_history_matches_the_served_release(self):
        history = json.loads(refresh_pipeline.RELEASE_HISTORY_PATH.read_text(encoding="utf-8"))
        served = refresh_pipeline._current_classification_dir()
        self.assertEqual(history["current_release"], served.name)
        entry = next(e for e in history["releases"] if e["release"] == served.name)
        self.assertTrue(entry["in_repository"])
        self.assertEqual(entry["files_sha256"], refresh_pipeline.release_files_sha256(served))
        manifest = load_manifest(str(refresh_pipeline.DATA_DIR))
        snapshot_ids = {s["snapshot_id"] for s in manifest["content_snapshots"]}
        for release in history["releases"]:
            self.assertIn(release["source_snapshot_id"], snapshot_ids, release["release"])

    def test_publishing_adds_the_release_and_marks_it_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            history_path = tmp / "history.json"
            history_path.write_text(json.dumps({
                "current_release": "outputs_classified_old", "releases": [{"release": "outputs_classified_old"}],
            }), encoding="utf-8")
            release = tmp / "outputs_classified_new"
            release.mkdir()
            (release / "layer_classifications.csv").write_bytes(b"a\r\n1\r\n")
            (release / "run_metadata.json").write_text(json.dumps({
                "model": "m", "effort": "high", "prompt_version": "p", "taxonomy_version": "t",
                "source_register": "register_snapshots/abc/canonical.csv", "n_projects": 1,
            }), encoding="utf-8")
            refresh_pipeline.record_release_history(
                release, source_snapshot_id="sha256:abc", history_path=history_path
            )
            history = json.loads(history_path.read_text(encoding="utf-8"))
            self.assertEqual(history["current_release"], "outputs_classified_new")
            entry = history["releases"][-1]
            self.assertEqual(entry["source_register"], "data/register_snapshots/abc/canonical.csv")
            self.assertEqual(entry["source_snapshot_id"], "sha256:abc")
            self.assertEqual(
                entry["files_sha256"]["layer_classifications.csv"],
                hashlib.sha256(b"a\n1\n").hexdigest(),
            )
            with self.assertRaises(ValueError):
                refresh_pipeline.record_release_history(
                    release, source_snapshot_id="sha256:abc", history_path=history_path
                )
