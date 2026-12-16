"""The exploratory notice sits on the model-generated views, and only there.

The notice names the model in reader-facing form ("Fable 5"). These tests fail
if a new classification run changes the model and the wording is left behind,
and if the notice spreads to the deterministic views or the whole site.
"""

import re

from dash.development.base_component import Component

from dashboard.config import RELEASE_MODEL
from dashboard.layout.about import build_about_tab
from dashboard.layout.analysis import build_analysis_tab
from dashboard.layout.notice import (
    MODEL_COLUMN_CAPTION,
    RELEASE_MODEL_DISPLAY,
    build_exploratory_notice,
)


def _text(node) -> str:
    """All string content under a component, in order."""
    if isinstance(node, str):
        return node
    if isinstance(node, (list, tuple)):
        return " ".join(_text(child) for child in node)
    if isinstance(node, Component):
        return _text(getattr(node, "children", None))
    return ""


def _find(node, component_id):
    if isinstance(node, Component):
        if getattr(node, "id", None) == component_id:
            return node
        children = getattr(node, "children", None)
        if isinstance(children, (list, tuple)):
            for child in children:
                found = _find(child, component_id)
                if found is not None:
                    return found
        elif children is not None:
            return _find(children, component_id)
    return None


# The views that display LLM labels, and so carry the notice.
MODEL_GENERATED_VIEWS = (
    "overall-distribution",
    "domain-purpose-trends",
    "domain-purpose-breakdown",
    "domain-cooccurrence",
    "cross-cutting-tags",
)


def test_notice_is_on_every_model_generated_view():
    analysis = build_analysis_tab()
    for view in MODEL_GENERATED_VIEWS:
        assert _find(analysis, f"exploratory-notice-{view}") is not None, view


def test_notice_is_not_site_wide():
    from dashboard.app import app

    # It belongs to the model-generated views, not to the shell around the
    # tabs, where it would caveat the deterministic views too.
    shell = [child for child in app.layout.children
             if getattr(child, "id", None) != "main-tabs"]
    for child in shell:
        assert _find(child, "exploratory-notice") is None
    assert "exploratory-notice" not in _text(app.layout)


def test_enriched_register_gets_a_caption_not_a_banner():
    enriched = _find(build_analysis_tab(), "model-column-caption")
    assert enriched is not None, "the Enriched Register has no model-column caption"
    assert "have not been checked project by project" in MODEL_COLUMN_CAPTION


def test_notice_carries_the_four_claims_it_has_to_make():
    text = _text(build_exploratory_notice("overall-distribution"))
    assert "Exploratory dashboard." in text
    assert "Research Domain" in text and "Analytical Purpose" in text
    assert "large language model" in text
    assert "have not been checked project by project" in text
    assert "particular caution" in text
    assert "See About for details." in text


def test_notice_model_name_tracks_the_recorded_run():
    # "claude-fable-5" -> "fable 5"; a model change breaks this and forces the
    # banner wording to be revisited rather than silently going stale.
    recorded = re.sub(r"^claude-", "", RELEASE_MODEL).replace("-", " ").lower()
    assert recorded in _text(build_exploratory_notice("overall-distribution")).lower(), (
        f"banner says {RELEASE_MODEL_DISPLAY!r} but the run recorded {RELEASE_MODEL!r}"
    )


def test_about_tab_separates_the_two_layers_and_cites_the_study():
    # The markdown is hard-wrapped, so compare on collapsed whitespace.
    text = " ".join(_text(build_about_tab()).split())
    for claim in (
        "Deterministic layer",
        "Model-generated layer",
        "not produced, endorsed or",
        "three trained coders",
        "150 register entries",
        "Manuscript submitted for publication.",
        "10.17605/OSF.IO/8SN2J",
        RELEASE_MODEL,
        RELEASE_MODEL_DISPLAY,
        "rule-based, reproducible look-ups",
        "Demographic disparities / equity tag",
        "93% of domain label sets",
        "95% of purpose label sets",
        "What is population data used for?",
    ):
        assert claim in text, f"About tab is missing: {claim!r}"
    # The deterministic facets moved out of Thematic Analysis.
    assert "facets of Thematic Analysis" not in text
    assert "researcher sector facet" in text
    # The journal is not named while the manuscript is under review.
    assert "International Journal of Population Data Science" not in text
    assert "IJPDS" not in text


def test_about_tab_dates_are_read_from_the_recorded_run_not_written_down():
    from dashboard.config import (
        CLASSIFICATION_RUN_DATE, CLASSIFICATION_RUN_ID, REGISTER_SNAPSHOT_DATE,
    )

    text = _text(build_about_tab())
    for value in (CLASSIFICATION_RUN_DATE, CLASSIFICATION_RUN_ID, REGISTER_SNAPSHOT_DATE):
        assert value in text, value
    assert "an unrecorded date" not in text


def test_about_tab_does_not_call_the_labels_validated_or_accurate():
    text = _text(build_about_tab()).lower()
    # The study is described; the labels themselves are not given that status.
    for phrase in ("validated labels", "labels are validated", "accurate labels",
                   "labels are accurate"):
        assert phrase not in text, f"About tab overclaims: {phrase!r}"
