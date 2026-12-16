"""Deterministic facet sections for the Dataset Demand and Institutions sub-tabs.

These views are rule-based look-ups from the register and
analysis/register_reference.yaml, computed over the whole register. They use no
LLM output, so they sit with the other register views rather than in the
Thematic Analysis (Experimental) tab.
"""

from dash import dcc, html
import dash_bootstrap_components as dbc

from dashboard import reference_definitions
from dashboard.charts.template import CHART_HEIGHT
from dashboard.layout.analysis.common import analysis_graph, metric_dropdown

_MD_STYLE = {"fontSize": "0.88rem", "lineHeight": "1.6"}
COMPACT_DISTRIBUTION_HEIGHT = 280
RECORD_LINKAGE_TREND_HEIGHT = 440
RESEARCHER_SECTOR_MATRIX_HEIGHT = 500

DATASET_FACETS = ("Record linkage", "Collection method", "Temporal structure", "Unit of observation")
INSTITUTION_FACETS = ("Researcher sector",)


def _facet_intro() -> html.P:
    return html.P(
        "Rule-based look-ups derived from the register and "
        "analysis/register_reference.yaml: exact and reproducible, with no model involved.",
        className="section-desc",
    )


def _definition_detail(detail: dict) -> html.Div:
    content = detail["content"]
    if isinstance(content, list):
        body = html.Ul([html.Li(item) for item in content], className="mb-0")
    else:
        body = dcc.Markdown(content, style=_MD_STYLE)
    return html.Div([
        html.Strong(detail["title"]),
        body,
    ], className="mb-2")


def _deterministic_facet_definition(facet: dict) -> html.Div:
    return html.Div([
        html.H5(facet["name"], className="mb-1"),
        html.P([
            html.Strong("Values: "),
            ", ".join(facet["values"]),
        ], className="text-muted small mb-2"),
        dcc.Markdown(f"**Rule:** {facet['rule']}", style=_MD_STYLE),
        html.Details([
            html.Summary("Worked edge cases and secondary rules"),
            html.Div(
                [_definition_detail(detail) for detail in facet["details"]],
                className="mt-2",
            ),
        ], className="mb-3"),
    ], className="mb-3")


def deterministic_definitions_section(facet_names=None) -> html.Div:
    """The facet rules read from analysis/register_reference.yaml.

    ``facet_names`` limits the section to the named facets; None shows all.
    """
    facets = [
        facet
        for facet in reference_definitions.deterministic_facets()
        if facet_names is None or facet["name"] in facet_names
    ]
    return html.Div([
        html.P(
            "These facets are derived deterministically from the register via fixed rules — "
            "exact, reproducible, auditable. The rules below are read from "
            "analysis/register_reference.yaml.",
            className="section-desc",
        ),
        dcc.Markdown(reference_definitions.meta_principle(), style=_MD_STYLE),
        html.Hr(),
        *[_deterministic_facet_definition(facet) for facet in facets],
    ], className="deterministic-defs")


def _definitions_accordion(facet_names, title: str) -> dbc.Accordion:
    return dbc.Accordion(
        [
            dbc.AccordionItem(
                deterministic_definitions_section(facet_names),
                title=title,
            ),
        ],
        start_collapsed=True,
        className="mt-3 mb-4",
    )


def _compact_distribution(graph_id: str) -> dbc.Col:
    return dbc.Col(
        analysis_graph(graph_id, height=COMPACT_DISTRIBUTION_HEIGHT),
        lg=4,
        md=6,
    )


def build_record_linkage_section() -> html.Section:
    """Share of projects using linked data, overall and over time."""
    return html.Section([
        html.H4("Record linkage", className="mt-4"),
        _facet_intro(),
        dbc.Row([_compact_distribution("deterministic-record-linkage-distribution")], className="g-3"),
        metric_dropdown("deterministic-record-linkage-trend-metric"),
        dbc.Row([
            dbc.Col([
                html.Label("Breakdown", className="filter-label"),
                dcc.Dropdown(
                    id="deterministic-record-linkage-trend-view",
                    options=[
                        {"label": "Any linked data", "value": "any"},
                        {"label": "Cross- vs within-domain", "value": "split"},
                    ],
                    value="any",
                    clearable=False,
                    searchable=False,
                ),
            ], md=3),
            dbc.Col([
                html.Label("Granularity", className="filter-label"),
                dcc.Dropdown(
                    id="deterministic-record-linkage-trend-granularity",
                    options=[
                        {"label": "Year", "value": "year"},
                        {"label": "Quarter", "value": "quarter"},
                    ],
                    value="year",
                    clearable=False,
                    searchable=False,
                ),
            ], md=3),
        ], className="mb-2 g-2"),
        analysis_graph("deterministic-record-linkage-trend", height=RECORD_LINKAGE_TREND_HEIGHT),
    ])


def build_dataset_properties_section() -> html.Section:
    """Unit of observation, collection method and temporal structure of the datasets used."""
    return html.Section([
        html.H4("Dataset properties", className="mt-4"),
        _facet_intro(),
        html.H5("Unit of observation", className="mt-3 mb-1"),
        dbc.Row([_compact_distribution("deterministic-unit-distribution")], className="g-3"),
        metric_dropdown("deterministic-unit-trend-metric"),
        analysis_graph("deterministic-unit-trend", height=CHART_HEIGHT),
        html.H5("Collection method and temporal structure", className="mt-4 mb-1"),
        dbc.Row([
            _compact_distribution("deterministic-collection-method-distribution"),
            _compact_distribution("deterministic-temporal-structure-distribution"),
        ], className="g-3"),
        html.P(
            "These trends recompute each year's share from the per-project facets. "
            "Multi-count: a project using both survey and administrative data "
            "counts in both lines (likewise for temporal structure), so shares "
            "can sum past 100%.",
            className="section-desc mt-3",
        ),
        metric_dropdown("deterministic-collection-method-trend-metric"),
        analysis_graph("deterministic-collection-method-trend", height=CHART_HEIGHT),
        metric_dropdown("deterministic-temporal-structure-trend-metric"),
        analysis_graph("deterministic-temporal-structure-trend", height=CHART_HEIGHT),
        _definitions_accordion(DATASET_FACETS, "How these facets are defined"),
    ])


def build_researcher_sector_section() -> html.Section:
    """Which sectors researchers come from, and which sectors work together."""
    return html.Section([
        html.H4("Researcher sector", className="mt-4"),
        _facet_intro(),
        dbc.Row([_compact_distribution("deterministic-researcher-sector-distribution")], className="g-3"),
        metric_dropdown("deterministic-researcher-sector-trend-metric"),
        analysis_graph("deterministic-researcher-sector-trend", height=CHART_HEIGHT),
        analysis_graph(
            "deterministic-researcher-sector-cooccurrence",
            height=RESEARCHER_SECTOR_MATRIX_HEIGHT,
        ),
        _definitions_accordion(INSTITUTION_FACETS, "How researcher sector is defined"),
    ])
