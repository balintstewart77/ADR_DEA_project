from pathlib import Path

import pytest


HISTORICAL_OWNER_TESTS = {
    "test_participant_documents_are_version_1_and_manifestable_without_exact_case",
    "test_candidate_0_1_controlled_artefacts_are_byte_identical",
}


# REDCap build materials removed from the public tree on 9 Dec 2026
# (participant materials and superseded data dictionaries; see
# preregistration/package/06_redcap/README.md). They remain in Git history.
# Tests that read them run only when local copies are restored; otherwise the
# private_data marker skips them (or fails them under --require-private).
ARCHIVED_REDCAP_INPUTS = (
    "preregistration/package/06_redcap/participant_materials/Project_Owner_Participant_Information_and_Consent_v3.docx",
    "preregistration/package/06_redcap/redcap_data_dictionary_candidate.csv",
    "preregistration/package/06_redcap/project_owner_redcap_data_dictionary_candidate_0.4.csv",
    "preregistration/package/06_redcap/live_snapshots/redcap_live_dictionary_candidate_0.7_final_2026-07-22.csv",
)
ARCHIVED_REDCAP_MODULES = {
    "test_project_owner_redcap_candidate.py",
    "test_project_owner_redcap_candidate_0_2.py",
    "test_project_owner_redcap_candidate_0_3.py",
    "test_project_owner_redcap_candidate_0_4.py",
    "test_validate_redcap_candidate.py",
    "test_verify_redcap_candidate_0_7_freeze.py",
    "test_owner_submission_documents.py",
}
ARCHIVED_REDCAP_TESTS = {
    "test_generate_formal_validation_assignments.py::test_import_contract_omits_sampling_model_and_response_fields",
    "test_preregistration_manifest_integrity.py::test_manifest_artifact_bytes_match_recorded_identity[RED-038]",
    "test_preregistration_manifest_integrity.py::test_paths_ownership_and_tracked_preregistration_coverage",
}


ROOT = Path(__file__).resolve().parents[1]


def pytest_ignore_collect(collection_path, config):
    """Leave the archived REDCap build tests out of the run when their inputs are absent.

    These modules are preregistered artifacts (see preregistration_artifact_manifest.csv),
    so they stay in the tree byte-for-byte. Without the archived inputs every test in
    them would only be reported as skipped; they are not collected instead. They run
    again once local copies are restored, and --require-private still fails on the
    missing inputs.
    """
    if collection_path.name not in ARCHIVED_REDCAP_MODULES:
        return None
    if config.getoption("--require-private"):
        return None
    if all((ROOT / relative).is_file() for relative in ARCHIVED_REDCAP_INPUTS):
        return None
    return True


def pytest_collection_modifyitems(items):
    for item in items:
        if item.path.name == "test_project_owner_redcap_candidate_0_2.py" and item.name in HISTORICAL_OWNER_TESTS:
            item.add_marker(pytest.mark.git_history)
        if item.path.name in ARCHIVED_REDCAP_MODULES or f"{item.path.name}::{item.name}" in ARCHIVED_REDCAP_TESTS:
            item.add_marker(pytest.mark.private_data(*ARCHIVED_REDCAP_INPUTS))


@pytest.fixture(autouse=True)
def historical_owner_contract(request, monkeypatch):
    if request.path.name != "test_project_owner_redcap_candidate_0_2.py" or request.node.name not in HISTORICAL_OWNER_TESTS:
        return
    snapshot = request.getfixturevalue("git_snapshot")("4d4e45c9f1d92d37b328a9f279b8a660c09a5779")
    for relative in (
        "preregistration/package/06_redcap/project_owner_redcap_branching_specification_candidate_0.1.yaml",
        "tests/fixtures/project_owner_candidate_0_1_synthetic_submissions.yaml",
    ):
        path = snapshot / relative
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    monkeypatch.setattr(request.module, "ROOT", snapshot)
