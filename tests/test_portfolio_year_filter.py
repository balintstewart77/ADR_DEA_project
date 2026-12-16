import hashlib
import json
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from dash.development.base_component import Component

from dashboard.callbacks.datasets import build_dataset_demand_figures
from dashboard.callbacks.explorer import _filter_accreditation_year_range
from dashboard.callbacks.portfolio import build_overall_figures, portfolio_filter_summary
from dashboard.charts.institutions import make_institution_bar, make_institution_trend
from dashboard.charts.uptake import make_exposure_rate_bar
from dashboard.data import registry, thematic, uptake
from dashboard.data.collection_view import COLLECTION_VIEW_INDIVIDUAL
from dashboard.data.filtering import _get_enriched_register_display_df
from dashboard.data.uptake import (
    FLAGSHIP_PRODUCTS,
    adoption_curve_table,
    product_summary_table,
)
from dashboard.data.year_filter import (
    DATE_FIELD,
    ObservationWindow,
    RECORD_KEY,
    YearRange,
    date_coverage,
    filter_records_by_year,
    filter_related_by_record_ids,
    observation_window,
    selected_record_ids,
    year_range,
)
from dashboard.layout.analysis import build_analysis_tab
from dashboard.layout.explorer import build_explorer_tab
from scripts.regenerate_dashboard_baselines import (
    PORTFOLIO_BASELINE_PATH,
    figure_data as _figure_data,
    loaded_register_path,
    sha256_payload as _sha256_payload,
)


ROOT = Path(__file__).resolve().parents[1]
BASELINE = json.loads(PORTFOLIO_BASELINE_PATH.read_text(encoding="utf-8"))
REGENERATE = "python -m scripts.regenerate_dashboard_baselines"
YEAR_SELECTION = BASELINE["year_selection"]


def test_baseline_was_recorded_for_the_register_the_dashboard_loads():
    contract = BASELINE["contract"]
    assert contract["source_path"] == loaded_register_path(), (
        f"Baseline recorded for {contract['source_path']}, but the dashboard loads "
        f"{loaded_register_path()}. After a register change, run: {REGENERATE}"
    )
    source = ROOT / contract["source_path"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == contract["source_sha256"]


def _component_by_id(root, component_id):
    if isinstance(root, Component):
        if getattr(root, "id", None) == component_id:
            return root
        children = getattr(root, "children", None)
        if isinstance(children, (list, tuple)):
            for child in children:
                found = _component_by_id(child, component_id)
                if found is not None:
                    return found
        elif children is not None:
            return _component_by_id(children, component_id)
    return None


def _all_component_ids(root):
    found = []
    if isinstance(root, Component):
        if getattr(root, "id", None):
            found.append(root.id)
        children = getattr(root, "children", None)
        if isinstance(children, (list, tuple)):
            for child in children:
                found.extend(_all_component_ids(child))
        elif children is not None:
            found.extend(_all_component_ids(children))
    return found


def test_shared_contract_preserves_record_units_and_invalid_date_policy():
    fixture = pd.DataFrame(
        {
            "Record ID": ["same/a", "same/b", "missing", "malformed", "boundary"],
            "Project ID": ["same", "same", "missing", "malformed", "boundary"],
            "Accreditation Date": [
                "15 Jan 2020", "20 Jun 2022", None, "not-a-date", "31 Dec 2023",
            ],
        }
    )
    bounds = year_range(fixture)

    assert filter_records_by_year(fixture, bounds.value, bounds)[RECORD_KEY].tolist() == fixture[RECORD_KEY].tolist()
    assert selected_record_ids(fixture, [2020, 2022], bounds) == ["same/a", "same/b"]
    assert selected_record_ids(fixture, [2023, 2023], bounds) == ["boundary"]
    assert date_coverage(fixture) == {
        "eligible_records": 5,
        "valid_year_records": 3,
        "missing_date_records": 1,
        "malformed_date_records": 1,
        "undated_or_invalid_records": 2,
    }

    related = pd.DataFrame(
        {
            "Record ID": ["same/a", "same/a", "same/b", "malformed"],
            "Project ID": ["same", "same", "same", "malformed"],
            "value": [1, 2, 3, 4],
        }
    )
    selected = filter_related_by_record_ids(related, ["same/a"])
    assert selected["value"].tolist() == [1, 2]
    assert "same/b" not in selected["Record ID"].tolist()

    explorer_display = fixture[["Project ID", DATE_FIELD]].copy()
    filtered, _ = _filter_accreditation_year_range(
        explorer_display, [2020, 2022], bounds.minimum, bounds.maximum,
    )
    assert filtered["Project ID"].tolist() == ["same", "same"]


def test_both_tabs_use_same_full_register_options_and_independent_state():
    explorer = build_explorer_tab()
    portfolio = build_analysis_tab()
    explorer_slider = _component_by_id(explorer, "browse-accreditation-year-filter")
    portfolio_slider = _component_by_id(portfolio, "portfolio-accreditation-year-filter")

    bounds = year_range(registry.df_all)
    assert explorer_slider.id != portfolio_slider.id
    assert explorer_slider.min == portfolio_slider.min == bounds.minimum
    assert explorer_slider.max == portfolio_slider.max == bounds.maximum
    assert explorer_slider.value == portfolio_slider.value == [bounds.minimum, bounds.maximum]
    assert BASELINE["contract"]["default_year_range"] == [bounds.minimum, bounds.maximum]
    assert explorer_slider.marks == portfolio_slider.marks
    assert getattr(explorer_slider, "persistence", None) is None
    assert getattr(portfolio_slider, "persistence", None) is None
    ids = _all_component_ids(portfolio)
    assert len(ids) == len(set(ids))


def test_current_date_coverage_and_derived_fields_reconcile_exactly():
    coverage = date_coverage(registry.df_all)
    assert coverage == BASELINE["date_coverage"]
    assert coverage["eligible_records"] == len(registry.df_all)
    dates = pd.to_datetime(registry.df_all[DATE_FIELD], errors="coerce")
    assert dates.dt.year.astype("Int64").equals(registry.df_all["Year"].astype("Int64"))
    assert (dates.dt.to_period("Q") == registry.df_all["Quarter"]).all()
    yearly = dates.dt.year.value_counts().sort_index().to_dict()
    assert {str(year): int(count) for year, count in yearly.items()} == BASELINE["overall_yearly_counts"]
    assert sum(yearly.values()) + coverage["undated_or_invalid_records"] == len(registry.df_all)

    eligibility = BASELINE["eligibility"]
    for frame, expected in [
        (registry.df_datasets, eligibility["dataset_demand_record_units"]),
        (registry.df_institutions, eligibility["institution_record_units"]),
        (thematic.df_thematic_projects, eligibility["thematic_record_units"]),
    ]:
        record_units = frame.drop_duplicates(RECORD_KEY)
        assert record_units[RECORD_KEY].nunique() == expected
        assert record_units.groupby("Year").size().sum() == expected


def test_all_years_matches_prechange_numeric_baseline_exactly():
    bounds = year_range(registry.df_all)
    selected = filter_records_by_year(registry.df_all, bounds.value, bounds)
    assert selected[RECORD_KEY].tolist() == registry.df_all[RECORD_KEY].tolist()

    overall = build_overall_figures(bounds.value)
    datasets = build_dataset_demand_figures(
        10, None, "ALL", "count", COLLECTION_VIEW_INDIVIDUAL,
    )
    institutions = (
        make_institution_bar(registry.df_institutions, 10),
        make_institution_trend(registry.df_institutions, 8, registry.PARTIAL_YEAR_INFO),
    )
    curve = adoption_curve_table(
        "year", selected_products=FLAGSHIP_PRODUCTS, collection_view="grouped",
    )
    summary = product_summary_table(
        selected_products=FLAGSHIP_PRODUCTS, collection_view="grouped",
    )
    observed = {
        "overall_yearly": _sha256_payload(_figure_data(overall[0])),
        "overall_quarterly": _sha256_payload(_figure_data(overall[1])),
        "overall_srs": _sha256_payload(_figure_data(overall[2])),
        "datasets_top10": _sha256_payload(_figure_data(datasets[0])),
        "datasets_trend": _sha256_payload(_figure_data(datasets[1])),
        "datasets_provider": _sha256_payload(_figure_data(datasets[2])),
        "institutions_top10": _sha256_payload(_figure_data(institutions[0])),
        "institutions_trend_top8": _sha256_payload(_figure_data(institutions[1])),
        "uptake_curve": _sha256_payload(curve.to_dict("records")),
        "uptake_exposure_bar": _sha256_payload(_figure_data(make_exposure_rate_bar(summary))),
        "uptake_summary_table": _sha256_payload(summary.to_dict("records")),
    }
    assert observed == BASELINE["default_numeric_output_sha256"]

    aggregates = thematic.build_thematic_aggregates(thematic.df_thematic_projects)
    headlines = BASELINE["headlines"]
    assert len(registry.df_all) == headlines["retained_records"]
    assert aggregates["THEMATIC_PROJECT_COUNT"] == headlines["classified_records"]
    assert aggregates["THEMATIC_TAGGED_COUNT"] == headlines["tagged_records"]
    assert aggregates["LATENT_NO_LINKAGE_COUNT"] == headlines["latent_no_linkage"]
    assert aggregates["RESEARCHER_SECTOR_EXCLUDED_COUNT"] == headlines["researcher_sector_excluded"]
    table_names = {name for name, value in aggregates.items() if isinstance(value, pd.DataFrame)}
    assert table_names == set(BASELINE["thematic_numeric_table_sha256"])
    for name, expected_hash in BASELINE["thematic_numeric_table_sha256"].items():
        assert _sha256_payload(aggregates[name].to_dict("split")) == expected_hash


def test_single_year_selection_filters_before_expansion_and_combines_with_other_filters():
    year = YEAR_SELECTION["year"]
    bounds = year_range(registry.df_all)
    ids = selected_record_ids(registry.df_all, [year, year], bounds)
    assert len(ids) == YEAR_SELECTION["records"]
    assert registry.df_all.loc[registry.df_all[RECORD_KEY].isin(ids), "Project ID"].nunique() == YEAR_SELECTION["project_ids"]

    selected_datasets = filter_related_by_record_ids(registry.df_datasets, ids)
    selected_institutions = filter_related_by_record_ids(registry.df_institutions, ids)
    selected_thematic = filter_related_by_record_ids(thematic.df_thematic_projects, ids)
    assert selected_datasets[RECORD_KEY].nunique() == YEAR_SELECTION["dataset_records"]
    assert selected_institutions[RECORD_KEY].nunique() == YEAR_SELECTION["institution_records"]
    assert selected_thematic[RECORD_KEY].nunique() == YEAR_SELECTION["thematic_records"]

    aggregates = thematic.build_thematic_aggregates(selected_thematic)
    assert aggregates["df_thematic_a_totals"]["count"].sum() == YEAR_SELECTION["domain_label_total"]
    assert aggregates["df_thematic_c_totals"]["count"].sum() == YEAR_SELECTION["purpose_label_total"]
    assert aggregates["THEMATIC_TAGGED_COUNT"] == YEAR_SELECTION["tagged_records"]
    assert aggregates["LATENT_NO_LINKAGE_COUNT"] == YEAR_SELECTION["latent_no_linkage"]

    provider = "Office for National Statistics (ONS)"
    display, _ = _get_enriched_register_display_df(
        None, "ALL", provider, "ALL", "ALL", "ALL", "ALL", "ALL", "ALL",
        "ALL", "ALL", "ALL", "ALL", "ALL", ids,
    )
    provider_ids = set(
        registry.df_datasets.loc[
            registry.df_datasets["provider"].eq(provider), RECORD_KEY
        ]
    )
    assert len(display) == len(set(ids) & provider_ids)
    assert len(display) < len(ids)
    assert f"{len(ids):,} selected projects" in portfolio_filter_summary([year, year])

    from dashboard.app import app

    download = app.callback_map["enriched-download-csv.data"]["callback"].__wrapped__(
        1,
        None,
        *(["ALL"] * 13),
        [2019, 2026],
        2019,
        2026,
        [year, year],
    )
    exported = pd.read_csv(StringIO(download["content"]))
    exported_years = pd.to_datetime(
        exported[DATE_FIELD], errors="raise",
    ).dt.year.unique().tolist()
    assert len(exported) == len(ids)
    assert exported_years == [year]


def _synthetic_uptake_history():
    products = ["Early member", "Selected member", "Also selected member"]
    linked_products = [
        {
            "canonical": product,
            "short": product,
            "component_domains": ["Health", "Education"],
            "is_cross_domain": True,
            "flagship_collection": uptake.ADR_ENGLAND_FLAGSHIP_COLLECTION,
            "collection_label": "Synthetic collection",
        }
        for product in products
    ]
    metadata = pd.DataFrame([
        {
            "product": product,
            "short": product,
            "linkage_span": "Cross-domain",
            "flagship_collection": uptake.ADR_ENGLAND_FLAGSHIP_COLLECTION,
            "collection_label": "Synthetic collection",
            "is_adr_england_flagship": True,
            "flagship_group": "ADR England flagship",
        }
        for product in products
    ])
    register = pd.DataFrame([
        {
            "Record ID": "historical-early",
            "Accreditation Date": pd.Timestamp("2020-05-20"),
            "Year": 2020,
            "quarter_date": pd.Timestamp("2020-04-01"),
        },
        {
            "Record ID": "historical-selected",
            "Accreditation Date": pd.Timestamp("2022-05-20"),
            "Year": 2022,
            "quarter_date": pd.Timestamp("2022-04-01"),
        },
        {
            "Record ID": "late-2024",
            "Accreditation Date": pd.Timestamp("2024-11-15"),
            "Year": 2024,
            "quarter_date": pd.Timestamp("2024-10-01"),
        },
    ])
    matched = pd.DataFrame([
        {
            "Record ID": "historical-early", "project_key": "historical-early",
            "product": products[0], "Year": 2020,
            "quarter_date": pd.Timestamp("2020-04-01"),
        },
        {
            "Record ID": "historical-selected", "project_key": "historical-selected",
            "product": products[1], "Year": 2022,
            "quarter_date": pd.Timestamp("2022-04-01"),
        },
        {
            "Record ID": "late-2024", "project_key": "late-2024",
            "product": products[1], "Year": 2024,
            "quarter_date": pd.Timestamp("2024-10-01"),
        },
        {
            "Record ID": "late-2024", "project_key": "late-2024",
            "product": products[2], "Year": 2024,
            "quarter_date": pd.Timestamp("2024-10-01"),
        },
    ])
    first_seen = pd.Series({
        products[0]: pd.Timestamp("2020-04-01"),
        products[1]: pd.Timestamp("2022-04-01"),
        products[2]: pd.Timestamp("2024-10-01"),
    })
    return products, linked_products, metadata, register, matched, first_seen


def test_explicit_windows_preserve_completed_and_partial_calendar_boundaries():
    bounds = YearRange(2019, 2026)
    full = observation_window(
        bounds.value,
        bounds,
        register_start=pd.Timestamp("2019-01-01"),
        observation_cutoff=pd.Timestamp("2026-08-12"),
    )
    completed = observation_window(
        [2024, 2024],
        bounds,
        register_start=pd.Timestamp("2019-01-01"),
        observation_cutoff=pd.Timestamp("2026-08-12"),
    )
    partial = observation_window(
        [2026, 2026],
        bounds,
        register_start=pd.Timestamp("2019-01-01"),
        observation_cutoff=pd.Timestamp("2026-08-12"),
    )

    assert full == ObservationWindow(
        pd.Timestamp("2019-01-01"), pd.Timestamp("2026-08-12")
    )
    assert completed == ObservationWindow(
        pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01")
    )
    assert partial == ObservationWindow(
        pd.Timestamp("2026-01-01"), pd.Timestamp("2026-08-12")
    )
    assert uptake._exposure_years(
        pd.Timestamp("2020-04-01"),
        window_start=completed.start,
        window_end=completed.end,
    ) == 366 / 365.25
    assert uptake._exposure_years(
        pd.Timestamp("2020-04-01"),
        window_start=partial.start,
        window_end=partial.end,
    ) == 223 / 365.25


def test_historical_anchor_keeps_zero_use_periods_and_unavailable_shares():
    products, linked, metadata, register, matched, first_seen = _synthetic_uptake_history()
    window = ObservationWindow(pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01"))
    with patch.multiple(
        uptake,
        df_all=register,
        DF_PRODUCT_PROJECTS=matched,
        LINKED_PRODUCTS=linked,
        PRODUCT_METADATA=metadata,
        _first_seen_by_product=first_seen,
    ):
        quarters = uptake.adoption_curve_table(
            "quarter",
            selected_products=[products[1]],
            collection_view="individual",
            eligible_record_ids=["late-2024"],
            observation_window=window,
        )
        summary = uptake.product_summary_table(
            selected_products=[products[1]],
            collection_view="individual",
            eligible_record_ids=["late-2024"],
            observation_window=window,
        ).iloc[0]

    assert quarters["period_label"].tolist() == [
        "2024 Q1", "2024 Q2", "2024 Q3", "2024 Q4",
    ]
    assert quarters["count"].tolist() == [0, 0, 0, 1]
    assert quarters["total"].tolist() == [0, 0, 0, 1]
    assert quarters["pct_of_projects"].isna().tolist() == [True, True, True, False]
    assert quarters["pct_of_projects"].iloc[-1] == 100.0
    assert summary["exposure_start"] == pd.Timestamp("2022-04-01")
    assert summary["exposure_years"] == 1.0
    assert summary["total_projects"] == 1
    assert summary["projects_per_exposure_year"] == 1.0


def test_multi_year_zero_event_periods_and_group_anchor_survive_filtering():
    products, linked, metadata, register, matched, first_seen = _synthetic_uptake_history()
    window = ObservationWindow(pd.Timestamp("2023-01-01"), pd.Timestamp("2026-01-01"))
    with patch.multiple(
        uptake,
        df_all=register,
        DF_PRODUCT_PROJECTS=matched,
        LINKED_PRODUCTS=linked,
        PRODUCT_METADATA=metadata,
        _first_seen_by_product=first_seen,
    ):
        curve = uptake.adoption_curve_table(
            "year",
            selected_products=products,
            collection_view="grouped",
            eligible_record_ids=["late-2024"],
            observation_window=window,
        )
        summary = uptake.product_summary_table(
            selected_products=products,
            collection_view="grouped",
            eligible_record_ids=["late-2024"],
            observation_window=window,
        ).iloc[0]

    assert curve["Year"].tolist() == [2023, 2024, 2025]
    assert curve["count"].tolist() == [0, 1, 0]
    assert curve["requests"].tolist() == [0, 2, 0]
    assert curve["total"].tolist() == [0, 1, 0]
    assert curve["pct_of_projects"].isna().tolist() == [True, False, True]
    assert summary["exposure_start"] == pd.Timestamp("2020-04-01")
    assert summary["total_projects"] == 1
    expected_exposure = (pd.Timestamp("2026-01-01") - pd.Timestamp("2023-01-01")).days / 365.25
    assert summary["exposure_years"] == round(expected_exposure, 1)
    assert summary["projects_per_exposure_year"] == round(1 / expected_exposure, 1)


def test_missing_historical_anchor_is_explicitly_unavailable():
    missing = {
        "canonical": "Never observed",
        "short": "Never observed",
        "component_domains": [],
        "is_cross_domain": False,
        "flagship_collection": "",
        "collection_label": "",
    }
    empty_matches = pd.DataFrame(columns=[
        "Record ID", "project_key", "product", "Year", "quarter_date",
    ])
    with patch.multiple(
        uptake,
        DF_PRODUCT_PROJECTS=empty_matches,
        LINKED_PRODUCTS=[missing],
        _first_seen_by_product=pd.Series(dtype="datetime64[ns]"),
    ):
        row = uptake.product_summary_table(
            selected_products=["Never observed"],
            eligible_record_ids=[],
            observation_window=ObservationWindow(
                pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01")
            ),
        ).iloc[0]

    assert row["first_use"] == "Unavailable"
    assert pd.isna(row["exposure_years"])
    assert pd.isna(row["projects_per_exposure_year"])


def test_dataset_rate_uses_historical_availability_and_explicit_window():
    window = ObservationWindow(pd.Timestamp("2024-01-01"), pd.Timestamp("2025-01-01"))
    selected = pd.DataFrame([
        {"Record ID": "a", "Project ID": "a", "dataset": "Dataset A", "provider": "P", "Year": 2024},
        {"Record ID": "b", "Project ID": "b", "dataset": "Dataset A", "provider": "P", "Year": 2024},
    ])
    first_seen = pd.Series({"Dataset A": pd.Timestamp("2020-04-01")})
    with patch.object(uptake, "_dataset_first_seen", first_seen), patch.object(
        uptake, "_dataset_curated_date", return_value=pd.Timestamp("2018-06-01")
    ):
        exposure = uptake.dataset_exposure_table(window)
    figures = build_dataset_demand_figures(
        10, None, "ALL", "rate", COLLECTION_VIEW_INDIVIDUAL,
        source_df=selected, dataset_exposure=exposure,
    )

    expected_exposure = 366 / 365.25
    assert exposure.loc["Dataset A", "availability_date"] == pd.Timestamp("2018-06-01")
    assert exposure.loc["Dataset A", "exposure_years"] == expected_exposure
    assert list(figures[0].data[0].x) == [round(2 / expected_exposure, 2)]
    assert list(figures[0].data[0].customdata)[0][0] == 2


def test_empty_and_zero_exposure_execute_dataset_and_uptake_callback_paths():
    from dashboard.app import app

    dataset_key = next(key for key in app.callback_map if "datasets-topn-chart" in key)
    uptake_key = next(key for key in app.callback_map if "uptake-adoption-curves" in key)
    dataset_callback = app.callback_map[dataset_key]["callback"].__wrapped__
    uptake_callback = app.callback_map[uptake_key]["callback"].__wrapped__

    dataset_figures = dataset_callback(10, None, "ALL", "rate", [2030, 2030])
    uptake_figure, rate_figure, table = uptake_callback(
        "pct", "year", [FLAGSHIP_PRODUCTS[0]], "individual", [2030, 2030]
    )
    empty_curve, empty_rate, empty_table = uptake_callback(
        "count", "year", [], "individual", [2024, 2024]
    )

    for figure in [*dataset_figures, uptake_figure, rate_figure]:
        numeric_values = [
            value
            for trace in figure.data
            for axis in (getattr(trace, "x", None), getattr(trace, "y", None))
            if axis is not None
            for value in axis
            if isinstance(value, (int, float, np.integer, np.floating))
        ]
        assert all(np.isfinite(value) for value in numeric_values)
    assert any("No projects match" in str(item.text) for item in rate_figure.layout.annotations)
    assert table.rowData[0]["exposure_years"] == 0.0
    assert table.rowData[0]["projects_per_exposure_year"] is None
    assert not empty_curve.data
    assert not empty_rate.data
    assert empty_table.rowData == []


def test_zero_match_is_explicit_and_reset_value_restores_full_population():
    figures = build_overall_figures([2030, 2030])
    for figure in figures:
        assert any(
            "No projects match" in str(annotation.text)
            for annotation in figure.layout.annotations or []
        )
    assert "No selected projects" in portfolio_filter_summary([2030, 2030])
    bounds = year_range(registry.df_all)
    assert len(filter_records_by_year(registry.df_all, bounds.value, bounds)) == len(registry.df_all)


def test_every_portfolio_output_callback_depends_on_the_global_year_selection():
    from dashboard.app import app

    expected_outputs = {
        "overall-yearly-chart", "overall-quarterly-chart", "overall-srs-chart",
        "datasets-topn-chart", "datasets-trend-chart", "datasets-provider-chart",
        "institutions-bar-chart", "institutions-trend-chart",
        "uptake-adoption-curves", "uptake-exposure-rate-bar", "uptake-adoption-summary-table",
        "thematic-domain-totals", "thematic-purpose-totals", "thematic-domain-trend",
        "thematic-purpose-trend", "thematic-cross-domain-purpose",
        "thematic-domain-cooccurrence", "thematic-tag-trend",
        "thematic-covid-tag-domain", "thematic-demographic-tag-domain",
        "thematic-latent-demand", "deterministic-record-linkage-distribution",
        "deterministic-record-linkage-trend", "deterministic-domain-linkage-breakdown",
        "deterministic-researcher-sector-distribution",
        "deterministic-researcher-sector-cooccurrence", "deterministic-researcher-sector-trend",
        "deterministic-unit-distribution",
        "deterministic-unit-trend", "deterministic-collection-method-distribution",
        "deterministic-collection-method-trend",
        "deterministic-temporal-structure-distribution",
        "deterministic-temporal-structure-trend", "thematic-project-count",
        "thematic-tagged-summary", "thematic-latent-demand-summary",
        "enriched-register-table", "enriched-browse-count", "enriched-download-csv",
    }
    covered = set()
    for callback_key, metadata in app.callback_map.items():
        dependencies = [*metadata.get("inputs", []), *metadata.get("state", [])]
        if not any(item.get("id") == "portfolio-accreditation-year-filter" for item in dependencies):
            continue
        covered.update(
            output_id for output_id in expected_outputs
            if output_id in callback_key
        )
    assert covered == expected_outputs

    layout_text = str(build_analysis_tab().to_plotly_json())
    assert "indicative rather than definitive" in layout_text
    assert "Indicative — mixed analytical layers." in layout_text
