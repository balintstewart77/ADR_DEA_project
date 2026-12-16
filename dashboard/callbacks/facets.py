"""Deterministic facet callbacks (Dataset Demand and Institutions sub-tabs).

The facets are merged onto the whole register (``df_all``), not onto the
classified projects, so these charts need no LLM output and cover every
register record, including any not yet classified.
"""

from functools import lru_cache

from dash import Input, Output

from dashboard.charts.template import CHART_HEIGHT, annotate_empty
from dashboard.charts.thematic import (
    RESEARCHER_SECTOR_COLOURS,
    make_compact_distribution_bar,
    make_record_linkage_trend,
    make_researcher_sector_cooccurrence,
    make_thematic_trend,
)
from dashboard.data.deterministic import DETERMINISTIC_FACET_COLUMNS
from dashboard.data.facets import _merge_deterministic_facets, build_facet_aggregates
from dashboard.data.registry import PARTIAL_YEAR_INFO, df_all
from dashboard.data.year_filter import filter_related_by_record_ids, selected_record_ids, year_range


_YEAR_RANGE = year_range(df_all)
df_register_facets = _merge_deterministic_facets(df_all, DETERMINISTIC_FACET_COLUMNS)

_MULTI_COUNT_NOTE = "Multi-count: a project carrying both values counts in both lines."
_SECTOR_MULTI_COUNT_NOTE = (
    "Multi-count: a project with researchers from more than one sector counts in each of their lines."
)


@lru_cache(maxsize=16)
def _cached_aggregates(selection_key: tuple) -> dict:
    record_ids = selected_record_ids(df_all, selection_key, _YEAR_RANGE)
    selected = filter_related_by_record_ids(df_register_facets, record_ids)
    return build_facet_aggregates(selected)


def _aggregates(selection) -> dict:
    return _cached_aggregates(tuple(selection or ()))


def _metric_col(metric_mode):
    return "pct_of_projects" if (metric_mode or "pct") == "pct" else "count"


def _facet_trend_figure(df_by_year, category_col, colours, metric, title, note=_MULTI_COUNT_NOTE):
    fig = make_thematic_trend(
        df_by_year, category_col, colours, _metric_col(metric), title,
        height=CHART_HEIGHT,
        partial_year_info=PARTIAL_YEAR_INFO,
    )
    fig.add_annotation(
        text=note,
        xref="paper", yref="paper",
        x=0, y=1.07, showarrow=False,
        xanchor="left", yanchor="bottom",
        font=dict(size=10, color="#7f8c8d"),
    )
    return fig


def register(app):
    @app.callback(
        Output("deterministic-record-linkage-distribution", "figure"),
        Output("deterministic-collection-method-distribution", "figure"),
        Output("deterministic-temporal-structure-distribution", "figure"),
        Output("deterministic-unit-distribution", "figure"),
        Output("deterministic-researcher-sector-distribution", "figure"),
        Output("deterministic-researcher-sector-cooccurrence", "figure"),
        Input("main-tabs", "active_tab"),
        Input("portfolio-accreditation-year-filter", "value"),
    )
    def update_facet_distributions(_active_tab, year_selection):
        data = _aggregates(year_selection)
        empty = data["FACET_PROJECT_COUNT"] == 0
        figures = (
            make_compact_distribution_bar(
                data["df_record_linkage_totals"],
                "record_linkage",
                "Record Linkage",
                height=280,
            ),
            make_compact_distribution_bar(
                data["df_collection_method_totals"],
                "collection_method",
                "Collection method",
                multi_count=True,
                height=280,
            ),
            make_compact_distribution_bar(
                data["df_temporal_structure_totals"],
                "temporal_structure",
                "Temporal structure",
                multi_count=True,
                height=280,
            ),
            make_compact_distribution_bar(
                data["df_unit_totals"],
                "unit_of_observation",
                "Unit of observation",
                multi_count=True,
                height=280,
            ),
            make_compact_distribution_bar(
                data["df_researcher_sector_totals"],
                "researcher_sector",
                "Researcher sector",
                multi_count=True,
                height=280,
            ),
            make_researcher_sector_cooccurrence(
                data["df_researcher_sector_cooccurrence"],
                excluded_count=data["RESEARCHER_SECTOR_EXCLUDED_COUNT"],
            ),
        )
        return tuple(annotate_empty(fig, empty) for fig in figures)

    @app.callback(
        Output("deterministic-record-linkage-trend", "figure"),
        Input("deterministic-record-linkage-trend-metric", "value"),
        Input("deterministic-record-linkage-trend-view", "value"),
        Input("deterministic-record-linkage-trend-granularity", "value"),
        Input("portfolio-accreditation-year-filter", "value"),
    )
    def update_record_linkage_trend(metric, view, granularity, year_selection):
        data = _aggregates(year_selection)
        selected_granularity = granularity or "year"
        source = (
            data["df_record_linkage_by_quarter"]
            if selected_granularity == "quarter"
            else data["df_record_linkage_by_year"]
        )
        fig = make_record_linkage_trend(
            source,
            metric=metric or "pct",
            granularity=selected_granularity,
            partial_year_info=PARTIAL_YEAR_INFO,
            view=view or "any",
        )
        return annotate_empty(fig, data["FACET_PROJECT_COUNT"] == 0)

    @app.callback(
        Output("deterministic-collection-method-trend", "figure"),
        Input("deterministic-collection-method-trend-metric", "value"),
        Input("portfolio-accreditation-year-filter", "value"),
    )
    def update_collection_method_trend(metric, year_selection):
        data = _aggregates(year_selection)
        fig = _facet_trend_figure(
            data["df_collection_method_by_year"],
            "collection_method",
            {"Survey": "#e76f51", "Administrative": "#2a9d8f"},
            metric,
            "Collection Method Over Time",
        )
        return annotate_empty(fig, data["FACET_PROJECT_COUNT"] == 0)

    @app.callback(
        Output("deterministic-temporal-structure-trend", "figure"),
        Input("deterministic-temporal-structure-trend-metric", "value"),
        Input("portfolio-accreditation-year-filter", "value"),
    )
    def update_temporal_structure_trend(metric, year_selection):
        data = _aggregates(year_selection)
        fig = _facet_trend_figure(
            data["df_temporal_structure_by_year"],
            "temporal_structure",
            {"Cross-sectional": "#f4a261", "Longitudinal": "#6a3d9a"},
            metric,
            "Temporal Structure Over Time",
        )
        return annotate_empty(fig, data["FACET_PROJECT_COUNT"] == 0)

    @app.callback(
        Output("deterministic-unit-trend", "figure"),
        Input("deterministic-unit-trend-metric", "value"),
        Input("portfolio-accreditation-year-filter", "value"),
    )
    def update_unit_trend(metric, year_selection):
        data = _aggregates(year_selection)
        fig = _facet_trend_figure(
            data["df_unit_by_year"],
            "unit_of_observation",
            {
                "Individual": "#2a9d8f",
                "Household": "#e9c46a",
                "Business": "#264653",
                "Area": "#e76f51",
            },
            metric,
            "Unit of Observation Over Time",
        )
        return annotate_empty(fig, data["FACET_PROJECT_COUNT"] == 0)

    @app.callback(
        Output("deterministic-researcher-sector-trend", "figure"),
        Input("deterministic-researcher-sector-trend-metric", "value"),
        Input("portfolio-accreditation-year-filter", "value"),
    )
    def update_researcher_sector_trend(metric, year_selection):
        data = _aggregates(year_selection)
        fig = _facet_trend_figure(
            data["df_researcher_sector_by_year"],
            "researcher_sector",
            RESEARCHER_SECTOR_COLOURS,
            metric,
            "Researcher Sector Over Time",
            note=_SECTOR_MULTI_COUNT_NOTE,
        )
        return annotate_empty(fig, data["FACET_PROJECT_COUNT"] == 0)
