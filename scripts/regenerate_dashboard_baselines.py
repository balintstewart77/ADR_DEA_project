"""Regenerate the dashboard regression baselines from the current register.

Two test fixtures record the dashboard's numeric outputs for the register
snapshot the dashboard loads:

    tests/fixtures/portfolio_analysis_prechange_baseline.json
        Portfolio chart/table hashes, headline counts, and the 2024 selection.
    tests/fixtures/filter_option_count_baseline.json
        Filter option counts and two representative filtered exports.

Between register refreshes they catch code changes that move a dashboard
number. When the register itself changes, the recorded values are expected
to move, so the refresh workflow runs this script and commits the result
into the refresh pull request, where the fixture diff shows which dashboard
outputs changed.

Run it from the repository root after any change to the register data:

    python -m scripts.regenerate_dashboard_baselines

The tests import the hashing helpers below, so the recorded values and the
checked values are computed in the same way.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.utils import PlotlyJSONEncoder

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
PORTFOLIO_BASELINE_PATH = FIXTURES / "portfolio_analysis_prechange_baseline.json"
FILTER_BASELINE_PATH = FIXTURES / "filter_option_count_baseline.json"

# The single-year selection the year-filter test exercises in detail.
SELECTION_YEAR = 2024

# Representative filtered exports. Each filter value is chosen to select a
# small, stable set of records; the export hash covers every displayed column.
EXPLORER_EXAMPLE_FILTERS = {
    "dataset": "2020 Wave 1 Labour Force Survey",
    "provider": "ALL",
    "institution": "ALL",
    "tre": "ALL",
    "search": None,
}
ENRICHED_EXAMPLE_FILTERS = {
    "domain": "Unclear from Register Entry",
    "dataset": "ALL",
    "provider": "ALL",
    "institution": "ALL",
    "tre": "ALL",
    "search": None,
}


# ---------------------------------------------------------------------------
# Hashing helpers (shared with the tests)
# ---------------------------------------------------------------------------

def normalise(value):
    """Convert numpy/pandas values to plain JSON types so hashes are stable."""
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if pd.isna(value) else float(value)
    if isinstance(value, (pd.Timestamp, pd.Period)):
        return str(value)
    if isinstance(value, np.ndarray):
        if value.dtype.kind == "M":
            value = value.astype("datetime64[us]")
        return [normalise(item) for item in value.tolist()]
    if isinstance(value, (list, tuple)):
        return [normalise(item) for item in value]
    if isinstance(value, dict):
        return {str(key): normalise(item) for key, item in value.items()}
    return value


def sha256_payload(payload) -> str:
    """SHA-256 of a canonical JSON rendering of a figure or table payload."""
    serialised = json.dumps(
        normalise(payload),
        sort_keys=True,
        separators=(",", ":"),
        cls=PlotlyJSONEncoder,
    )
    return hashlib.sha256(serialised.encode()).hexdigest()


def figure_data(figure) -> list[dict]:
    """The numeric content of a Plotly figure's traces, without styling."""
    return [
        {
            "type": trace.get("type"),
            "name": trace.get("name"),
            "x": trace.get("x"),
            "y": trace.get("y"),
            "z": trace.get("z"),
            "values": trace.get("values"),
            "labels": trace.get("labels"),
            "customdata": trace.get("customdata"),
        }
        for trace in figure.to_plotly_json().get("data", [])
    ]


def sha256_csv(frame: pd.DataFrame) -> str:
    """SHA-256 of a table's CSV export."""
    # Fixed line endings: to_csv defaults to os.linesep, which is \r\n on Windows.
    return hashlib.sha256(frame.to_csv(index=False, lineterminator="\n").encode()).hexdigest()


def loaded_register_path() -> str:
    """Repository-relative path of the register CSV the dashboard loaded."""
    from dashboard.data import registry

    return "data/" + str(registry.source_file).replace("\\", "/")


def loaded_register_version() -> str:
    """Nominal source date (YYYYMMDD) of the register the dashboard loaded."""
    from analysis.register_manifest import resolve_register_csv

    _, record = resolve_register_csv(version="current")
    if "data/" + record["csv"].replace("\\", "/") != loaded_register_path():
        raise RuntimeError("The dashboard did not load the manifest's current register snapshot")
    return record["version"]


# ---------------------------------------------------------------------------
# Portfolio baseline
# ---------------------------------------------------------------------------

def portfolio_numeric_hashes() -> dict[str, str]:
    """Hashes of every Portfolio chart and table at the default (all-years) view."""
    from dashboard.callbacks.datasets import build_dataset_demand_figures
    from dashboard.callbacks.portfolio import build_overall_figures
    from dashboard.charts.institutions import make_institution_bar, make_institution_trend
    from dashboard.charts.uptake import make_exposure_rate_bar
    from dashboard.data import registry
    from dashboard.data.collection_view import COLLECTION_VIEW_INDIVIDUAL
    from dashboard.data.uptake import FLAGSHIP_PRODUCTS, adoption_curve_table, product_summary_table
    from dashboard.data.year_filter import year_range

    bounds = year_range(registry.df_all)
    overall = build_overall_figures(bounds.value)
    datasets = build_dataset_demand_figures(10, None, "ALL", "count", COLLECTION_VIEW_INDIVIDUAL)
    institution_bar = make_institution_bar(registry.df_institutions, 10)
    institution_trend = make_institution_trend(
        registry.df_institutions, 8, registry.PARTIAL_YEAR_INFO,
    )
    curve = adoption_curve_table("year", selected_products=FLAGSHIP_PRODUCTS, collection_view="grouped")
    summary = product_summary_table(selected_products=FLAGSHIP_PRODUCTS, collection_view="grouped")
    return {
        "overall_yearly": sha256_payload(figure_data(overall[0])),
        "overall_quarterly": sha256_payload(figure_data(overall[1])),
        "overall_srs": sha256_payload(figure_data(overall[2])),
        "datasets_top10": sha256_payload(figure_data(datasets[0])),
        "datasets_trend": sha256_payload(figure_data(datasets[1])),
        "datasets_provider": sha256_payload(figure_data(datasets[2])),
        "institutions_top10": sha256_payload(figure_data(institution_bar)),
        "institutions_trend_top8": sha256_payload(figure_data(institution_trend)),
        "uptake_curve": sha256_payload(curve.to_dict("records")),
        "uptake_exposure_bar": sha256_payload(figure_data(make_exposure_rate_bar(summary))),
        "uptake_summary_table": sha256_payload(summary.to_dict("records")),
    }


def thematic_table_hashes(aggregates: dict) -> dict[str, str]:
    """Hashes of every table in the thematic aggregates (scalars are recorded separately)."""
    return {
        name: sha256_payload(value.to_dict("split"))
        for name, value in sorted(aggregates.items())
        if isinstance(value, pd.DataFrame)
    }


def year_selection_counts(year: int) -> dict:
    """Record units and thematic totals for one selected accreditation year."""
    from dashboard.data import registry, thematic
    from dashboard.data.year_filter import RECORD_KEY, filter_related_by_record_ids, selected_record_ids, year_range

    bounds = year_range(registry.df_all)
    ids = selected_record_ids(registry.df_all, [year, year], bounds)
    selected_thematic = filter_related_by_record_ids(thematic.df_thematic_projects, ids)
    aggregates = thematic.build_thematic_aggregates(selected_thematic)
    return {
        "year": year,
        "records": len(ids),
        "project_ids": int(
            registry.df_all.loc[registry.df_all[RECORD_KEY].isin(ids), "Project ID"].nunique()
        ),
        "dataset_records": int(filter_related_by_record_ids(registry.df_datasets, ids)[RECORD_KEY].nunique()),
        "institution_records": int(
            filter_related_by_record_ids(registry.df_institutions, ids)[RECORD_KEY].nunique()
        ),
        "thematic_records": int(selected_thematic[RECORD_KEY].nunique()),
        "domain_label_total": int(aggregates["df_thematic_a_totals"]["count"].sum()),
        "purpose_label_total": int(aggregates["df_thematic_c_totals"]["count"].sum()),
        "tagged_records": int(aggregates["THEMATIC_TAGGED_COUNT"]),
        "latent_no_linkage": int(aggregates["LATENT_NO_LINKAGE_COUNT"]),
    }


def domain_breadth_coverage() -> dict[str, int]:
    """Record coverage of the domain-breadth trend at the default (all-years) view."""
    from dashboard.data import registry, thematic
    from dashboard.data.year_filter import year_range

    bounds = year_range(registry.df_all)
    result = thematic.domain_breadth_aggregates(
        registry.df_all, thematic.df_thematic_projects, bounds.value, bounds,
    )
    return {key: int(value) for key, value in result["domain_breadth_selection_coverage"].items()}


def build_portfolio_baseline() -> dict:
    from dashboard.data import registry, thematic
    from dashboard.data.year_filter import DATE_FIELD, RECORD_KEY, date_coverage, year_range

    source_path = loaded_register_path()
    bounds = year_range(registry.df_all)
    dates = pd.to_datetime(registry.df_all[DATE_FIELD], errors="coerce")
    yearly = dates.dt.year.value_counts().sort_index()
    aggregates = thematic.build_thematic_aggregates(thematic.df_thematic_projects)
    return {
        "contract": {
            "register_version": loaded_register_version(),
            "source_path": source_path,
            "source_sha256": hashlib.sha256((ROOT / source_path).read_bytes()).hexdigest(),
            "record_key": RECORD_KEY,
            "date_field": DATE_FIELD,
            "date_parser": "pandas.to_datetime(format='%d %b %Y', errors='coerce')",
            "default_year_range": [int(bounds.minimum), int(bounds.maximum)],
        },
        "date_coverage": {key: int(value) for key, value in date_coverage(registry.df_all).items()},
        "headlines": {
            "retained_records": len(registry.df_all),
            "classified_records": int(aggregates["THEMATIC_PROJECT_COUNT"]),
            "tagged_records": int(aggregates["THEMATIC_TAGGED_COUNT"]),
            "latent_no_linkage": int(aggregates["LATENT_NO_LINKAGE_COUNT"]),
            "researcher_sector_excluded": int(aggregates["RESEARCHER_SECTOR_EXCLUDED_COUNT"]),
        },
        "eligibility": {
            "dataset_demand_record_units": int(registry.df_datasets[RECORD_KEY].nunique()),
            "institution_record_units": int(registry.df_institutions[RECORD_KEY].nunique()),
            "thematic_record_units": int(thematic.df_thematic_projects[RECORD_KEY].nunique()),
        },
        "overall_yearly_counts": {str(int(year)): int(count) for year, count in yearly.items()},
        "default_numeric_output_sha256": portfolio_numeric_hashes(),
        "thematic_numeric_table_sha256": thematic_table_hashes(aggregates),
        "year_selection": year_selection_counts(SELECTION_YEAR),
        "domain_breadth_selection_coverage": domain_breadth_coverage(),
    }


# ---------------------------------------------------------------------------
# Filter option baseline
# ---------------------------------------------------------------------------

def static_option_counts() -> dict[str, dict[str, list[dict]]]:
    """Project counts for every filter option, computed from the facet predicates.

    Explorer counts every retained register record; the Enriched Register
    counts only classified records. The dataset, provider, institution and
    processing-environment filters appear on both tabs, so their counts differ
    whenever some register records are not yet classified.
    """
    from dashboard.data.filtering import (
        _BROWSE_FACET_OPTIONS,
        _ENRICHED_FACET_OPTIONS,
        _ENRICHED_FACET_PREDICATES,
        _REGISTER_FACET_PREDICATES,
        _enriched_register_base,
    )
    from dashboard.data.registry import df_all

    counts: dict[str, dict[str, list[dict]]] = {"explorer": {}, "enriched": {}}
    for facet, options in _BROWSE_FACET_OPTIONS.items():
        counts["explorer"][facet] = [
            {
                "value": option["value"],
                "count": int(_REGISTER_FACET_PREDICATES[facet](df_all, option["value"])["Record ID"].nunique()),
            }
            for option in options if option["value"] != "ALL"
        ]
    base = _enriched_register_base()
    for facet, options in _ENRICHED_FACET_OPTIONS.items():
        counts["enriched"][facet] = [
            {
                "value": option["value"],
                "count": int(_ENRICHED_FACET_PREDICATES[facet](base, option["value"])["Record ID"].nunique()),
            }
            for option in options if option["value"] != "ALL"
        ]
    return counts


def representative_results() -> dict:
    """Record IDs and export hashes for one Explorer and one Enriched filter."""
    from dashboard.data.filtering import (
        _apply_register_filters,
        _get_browse_display_df,
        _get_enriched_register_display_df,
    )
    from dashboard.data.registry import df_all

    explorer = _get_browse_display_df(None, EXPLORER_EXAMPLE_FILTERS["dataset"], "ALL", "ALL", "ALL")
    # The Explorer table does not display Record ID, so read it from the filtered register.
    explorer_ids = _apply_register_filters(
        df_all, None, EXPLORER_EXAMPLE_FILTERS["dataset"], "ALL", "ALL", "ALL",
    )
    enriched, _ = _get_enriched_register_display_df(
        None, "ALL", "ALL", "ALL", "ALL", ENRICHED_EXAMPLE_FILTERS["domain"], "ALL", "ALL", "ALL",
    )
    enriched_ids, _ = _get_enriched_register_display_df(
        None, "ALL", "ALL", "ALL", "ALL", ENRICHED_EXAMPLE_FILTERS["domain"], "ALL", "ALL", "ALL",
        include_record_id=True,
    )
    return {
        "explorer": {
            "filters": EXPLORER_EXAMPLE_FILTERS,
            "record_ids": sorted(explorer_ids["Record ID"].astype(str)),
            "export_sha256": sha256_csv(explorer),
        },
        "enriched": {
            "filters": ENRICHED_EXAMPLE_FILTERS,
            "record_ids": sorted(enriched_ids["Record ID"].astype(str)),
            "export_sha256": sha256_csv(enriched),
        },
    }


def build_filter_baseline() -> dict:
    return {
        "release": loaded_register_version(),
        "source_path": loaded_register_path(),
        "static_option_counts": static_option_counts(),
        "representative_prechange_results": representative_results(),
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _write_json(path: Path, payload: dict) -> bool:
    """Write payload as indented JSON; return True if the file changed."""
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    previous = path.read_text(encoding="utf-8") if path.exists() else None
    if text == previous:
        return False
    path.write_text(text, encoding="utf-8", newline="\n")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true",
        help="Exit 1 if either fixture would change, without writing anything.",
    )
    args = parser.parse_args()

    outputs = {
        PORTFOLIO_BASELINE_PATH: build_portfolio_baseline(),
        FILTER_BASELINE_PATH: build_filter_baseline(),
    }
    changed = []
    for path, payload in outputs.items():
        if args.check:
            text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                changed.append(path)
        elif _write_json(path, payload):
            changed.append(path)

    for path in changed:
        print(f"{'stale' if args.check else 'updated'}: {path.relative_to(ROOT).as_posix()}")
    if not changed:
        print("Dashboard baselines already match the current register.")
    return 1 if (args.check and changed) else 0


if __name__ == "__main__":
    raise SystemExit(main())
