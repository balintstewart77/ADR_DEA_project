"""Names first seen in the 2026-11-30 register snapshot.

Organisation sectors follow researcher_sector_rule and dataset facets follow
the dataset rules in analysis/register_reference.yaml.
"""

import pytest
import yaml

from analysis.derive_register_properties import REFERENCE_PATH
from dashboard.dataset_normalisation import _clean_datasets_text, normalise_dataset_name
from dashboard.institution_normalisation import (
    _normalise_institution,
    institution_sector_for,
)


# Register spellings of organisations already in the reference.
ORGANISATION_VARIANTS = [
    ("Queen’s University Belfast", "Queen's University Belfast"),
    ("Department for the Economy (DfE) Northern Ireland",
     "Department for the Economy (Northern Ireland)"),
    # Oxford's Department of Education, not Northern Ireland's.
    ("Department of Education, University of Oxford", "University of Oxford"),
    ("University of Nottingham (Observatory for Mathematical Education)",
     "University of Nottingham"),
    ("University Collge London", "University College London (UCL)"),
]


@pytest.mark.parametrize("raw, canonical", ORGANISATION_VARIANTS)
def test_register_spellings_fold_into_one_organisation(raw, canonical):
    assert _normalise_institution(raw) == canonical


def test_new_organisation_carries_its_structural_sector():
    # Crest Advisory (UK) Limited is a private limited company.
    assert _normalise_institution("Crest Advisory") == "Crest Advisory"
    assert institution_sector_for("Crest Advisory") == "commercial"


DATASET_NAMES = [
    ("Longitudinal Study of Young Persons in England 2",
     "Longitudinal Study of Young People in England Cohort 2 (LSYPE2)"),
    ("Smart Energy Research Lab Observatory Data",
     "Smart Energy Research Lab Observatory Data"),
    ("Refugee Integration Outcomes Cohort Study",
     "Refugee Integration Outcomes (RIO) Cohort Study"),
    ("Annual PopulationSurvey Longitudinal - UK", "Annual Population Survey Longitudinal"),
    ("Linked Trade in Goods/Inter-Departmental Business Register",
     "Linked Trade-in-Goods/Inter-Departmental Business Register"),
]


@pytest.mark.parametrize("raw, canonical", DATASET_NAMES)
def test_new_dataset_spellings_normalise(raw, canonical):
    assert normalise_dataset_name(raw) == canonical


def test_new_datasets_have_reference_entries():
    reference = yaml.safe_load(REFERENCE_PATH.read_text(encoding="utf-8"))
    canonicals = {entry["canonical"] for entry in reference["datasets"]}
    for canonical in (
        "Longitudinal Study of Young People in England Cohort 2 (LSYPE2)",
        "Smart Energy Research Lab Observatory Data",
        "Refugee Integration Outcomes (RIO) Cohort Study",
    ):
        assert canonical in canonicals


def test_excel_carriage_return_separates_provider_lines():
    # 2026/177: read as a space, _x000D_ joined "HMRC" onto the line above.
    text = _clean_datasets_text(
        "Office for National Statistics: E-commerce Business Survey_x000D_\n"
        "HMRC; Office for National Statistics: Linked Trade in Goods/Inter-Departmental Business Register"
    )
    assert text.splitlines() == [
        "Office for National Statistics: E-commerce Business Survey",
        "HMRC; Office for National Statistics: Linked Trade in Goods/Inter-Departmental Business Register",
    ]


def test_data_service_catalogue_suffix_is_not_a_provider_header():
    # 2026/179: ", 2013-2021: Secure Access" is a UK Data Service title suffix.
    text = _clean_datasets_text(
        "Department for Education: Longitudinal Study of Young Persons in England 2, "
        "2013-2021: Secure Access"
    )
    assert text == "Department for Education: Longitudinal Study of Young Persons in England 2"


@pytest.mark.parametrize("header", [
    "Home Office, Office for National Statistics",
    "Department of Education; Department for the Economy; NISRA",
])
def test_joint_provider_headers_stay_on_one_line(header):
    assert _clean_datasets_text(f"{header}: Some Dataset") == f"{header}: Some Dataset"
