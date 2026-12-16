"""Deterministic register facets: aggregation for the portfolio views.

The facets (record linkage, collection method, temporal structure, unit of
observation and researcher sector) are rule-based look-ups derived from the
register and analysis/register_reference.yaml. Nothing here depends on the LLM
classifications, so the facet views can be built over the whole register.
The Thematic tab reuses these helpers for its mixed-layer views (domain by
record linkage, latent cross-domain demand).
"""

from collections import Counter
from itertools import combinations

import pandas as pd

from dashboard.data.deterministic import (
    RECORD_LINKAGE_DISPLAY_LABELS,
    display_deterministic_value,
    load_register_properties,
)


RESEARCHER_SECTOR_HEATMAP_ORDER = ["academic", "government", "third-sector", "commercial"]


def _split_semicolon_values(value) -> list[str]:
    if pd.isna(value):
        return []
    return [part.strip() for part in str(value).split(";") if part.strip()]


def _display_record_linkage(value: str) -> str:
    cleaned = str(value).strip()
    return RECORD_LINKAGE_DISPLAY_LABELS.get(cleaned, cleaned)


def _single_value_totals(
    df: pd.DataFrame,
    source_col: str,
    output_col: str,
    preferred_order: list[str] | None = None,
) -> pd.DataFrame:
    if source_col not in df.columns:
        return pd.DataFrame(columns=[output_col, "count"])
    counts: Counter = Counter()
    for value in df[source_col].fillna("").astype(str).str.strip():
        if value:
            counts[_display_record_linkage(value) if source_col == "record_linkage" else value] += 1
    if preferred_order:
        ordered = [value for value in preferred_order if value in counts]
        ordered.extend(sorted(value for value in counts if value not in ordered))
    else:
        ordered = sorted(counts)
    return pd.DataFrame(
        [{output_col: value, "count": int(counts[value])} for value in ordered],
        columns=[output_col, "count"],
    )


def _semicolon_value_totals(df: pd.DataFrame, source_col: str, output_col: str) -> pd.DataFrame:
    if source_col not in df.columns:
        return pd.DataFrame(columns=[output_col, "count"])
    counts: Counter = Counter()
    for values in df[source_col].dropna():
        counts.update(set(_split_semicolon_values(values)))
    return pd.DataFrame(
        [
            {
                output_col: display_deterministic_value(value),
                "count": int(counts[value]),
            }
            for value in sorted(counts)
        ],
        columns=[output_col, "count"],
    )


def _facet_values_by_year(df: pd.DataFrame, source_col: str, output_col: str) -> pd.DataFrame:
    """Yearly counts/shares for a semicolon multi-value deterministic facet.

    Multi-count: a project carrying both values (e.g. survey AND administrative
    data) counts under both, so shares can sum past 100%. The denominator is
    each year's project total. Explicit zeros so dips show.
    """
    columns = ["Year", output_col, "count", "total", "pct_of_projects"]
    if "Year" not in df.columns or source_col not in df.columns:
        return pd.DataFrame(columns=columns)

    work = df[["Year", source_col]].copy()
    work["Year"] = pd.to_numeric(work["Year"], errors="coerce")
    work = work[work["Year"].notna()]
    if work.empty:
        return pd.DataFrame(columns=columns)
    work["Year"] = work["Year"].astype(int)
    work["_values"] = work[source_col].apply(
        lambda v: sorted({
            display_deterministic_value(part)
            for part in _split_semicolon_values(v)
        })
    )

    years = sorted(work["Year"].unique())
    totals = work.groupby("Year").size()
    values = sorted({value for parts in work["_values"] for value in parts})
    exploded = work.explode("_values").dropna(subset=["_values"])
    grouped = exploded.groupby(["Year", "_values"]).size()
    rows = []
    for value in values:
        for year in years:
            total = int(totals.get(year, 0))
            count = int(grouped.get((year, value), 0))
            rows.append({
                "Year": year,
                output_col: value,
                "count": count,
                "total": total,
                "pct_of_projects": round(count / total * 100, 1) if total else 0.0,
            })
    return pd.DataFrame(rows, columns=columns)


def _record_linkage_by_year(df: pd.DataFrame) -> pd.DataFrame:
    columns = ["Year", "record_linkage", "count", "total", "pct_of_projects"]
    if "Year" not in df.columns or "record_linkage" not in df.columns:
        return pd.DataFrame(columns=columns)

    work = df[["Year", "record_linkage"]].copy()
    work["Year"] = pd.to_numeric(work["Year"], errors="coerce")
    work["record_linkage"] = work["record_linkage"].fillna("").astype(str).str.strip().apply(_display_record_linkage)
    work = work[work["Year"].notna() & (work["record_linkage"] != "")]
    if work.empty:
        return pd.DataFrame(columns=columns)

    work["Year"] = work["Year"].astype(int)
    years = sorted(work["Year"].unique())
    linkage_order = [
        value
        for value in ["No record linkage", "Within-domain", "Cross-domain"]
        if value in set(work["record_linkage"])
    ]
    rows = []
    grouped = work.groupby(["Year", "record_linkage"]).size()
    totals = work.groupby("Year").size()
    for year in years:
        total = int(totals.get(year, 0))
        for linkage in linkage_order:
            count = int(grouped.get((year, linkage), 0))
            rows.append({
                "Year": year,
                "record_linkage": linkage,
                "count": count,
                "total": total,
                "pct_of_projects": round(count / total * 100, 1) if total else 0.0,
            })
    return pd.DataFrame(rows, columns=columns)


def _record_linkage_by_quarter(df: pd.DataFrame) -> pd.DataFrame:
    columns = [
        "Year", "Quarter", "period_date", "period_label",
        "record_linkage", "count", "total", "pct_of_projects",
    ]
    required = {"Year", "Quarter", "record_linkage"}
    if not required.issubset(df.columns):
        return pd.DataFrame(columns=columns)

    work = df[["Year", "Quarter", "record_linkage"]].copy()
    work["Year"] = pd.to_numeric(work["Year"], errors="coerce")
    work["Quarter"] = work["Quarter"].fillna("").astype(str).str.strip()
    work["record_linkage"] = (
        work["record_linkage"].fillna("").astype(str).str.strip().apply(_display_record_linkage)
    )
    work = work[
        work["Year"].notna()
        & (work["Quarter"] != "")
        & (work["record_linkage"] != "")
    ].copy()
    if work.empty:
        return pd.DataFrame(columns=columns)

    periods = pd.PeriodIndex(work["Quarter"], freq="Q")
    work["Year"] = work["Year"].astype(int)
    work["period_date"] = periods.start_time
    work["period_label"] = [f"{period.year} Q{period.quarter}" for period in periods]
    period_order = (
        work[["Quarter", "period_date", "period_label", "Year"]]
        .drop_duplicates()
        .sort_values("period_date", kind="stable")
    )
    linkage_order = [
        value
        for value in ["No record linkage", "Within-domain", "Cross-domain"]
        if value in set(work["record_linkage"])
    ]
    grouped = work.groupby(["Quarter", "record_linkage"]).size()
    totals = work.groupby("Quarter").size()
    rows = []
    for _, period in period_order.iterrows():
        quarter = period["Quarter"]
        total = int(totals.get(quarter, 0))
        for linkage in linkage_order:
            count = int(grouped.get((quarter, linkage), 0))
            rows.append({
                "Year": int(period["Year"]),
                "Quarter": quarter,
                "period_date": period["period_date"],
                "period_label": period["period_label"],
                "record_linkage": linkage,
                "count": count,
                "total": total,
                "pct_of_projects": round(count / total * 100, 1) if total else 0.0,
            })
    return pd.DataFrame(rows, columns=columns)


def _researcher_sector_cooccurrence(df: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    order = RESEARCHER_SECTOR_HEATMAP_ORDER
    matrix = pd.DataFrame(0, index=order, columns=order, dtype=int)
    if "researcher_sectors" not in df.columns:
        return matrix, 0

    excluded_count = 0
    real_sectors = set(order)
    for value in df["researcher_sectors"].dropna():
        sectors = {
            sector
            for sector in _split_semicolon_values(value)
            if sector in real_sectors
        }
        if not sectors:
            excluded_count += 1
            continue
        if len(sectors) == 1:
            sector = next(iter(sectors))
            matrix.loc[sector, sector] += 1
        for first, second in combinations(sorted(sectors), 2):
            matrix.loc[first, second] += 1
            matrix.loc[second, first] += 1
    return matrix, excluded_count


def _merge_deterministic_facets(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    base = df.copy()
    for col in columns:
        if col in base.columns:
            base = base.drop(columns=col)

    if "Record ID" not in base.columns:
        for col in columns:
            base[col] = ""
        return base

    properties = load_register_properties(columns=columns)
    if properties.empty:
        for col in columns:
            base[col] = ""
        return base

    merged = base.merge(properties, on="Record ID", how="left")
    for col in columns:
        if col not in merged.columns:
            merged[col] = ""
        merged[col] = merged[col].fillna("").astype(str)
    return merged


def build_facet_aggregates(df: pd.DataFrame) -> dict:
    """Aggregate the deterministic facets over one record-filtered population."""
    work = df.copy()
    sector_matrix, sector_excluded = _researcher_sector_cooccurrence(work)
    return {
        "df_record_linkage_totals": _single_value_totals(
            work, "record_linkage", "record_linkage",
            ["No record linkage", "Cross-domain", "Within-domain"],
        ),
        "df_collection_method_totals": _semicolon_value_totals(
            work, "dataset_collection_methods", "collection_method",
        ),
        "df_temporal_structure_totals": _semicolon_value_totals(
            work, "dataset_temporal_structures", "temporal_structure",
        ),
        "df_unit_totals": _semicolon_value_totals(
            work, "dataset_units", "unit_of_observation",
        ),
        "df_researcher_sector_totals": _semicolon_value_totals(
            work, "researcher_sectors", "researcher_sector",
        ),
        "df_record_linkage_by_year": _record_linkage_by_year(work),
        "df_record_linkage_by_quarter": _record_linkage_by_quarter(work),
        "df_collection_method_by_year": _facet_values_by_year(
            work, "dataset_collection_methods", "collection_method",
        ),
        "df_temporal_structure_by_year": _facet_values_by_year(
            work, "dataset_temporal_structures", "temporal_structure",
        ),
        "df_unit_by_year": _facet_values_by_year(
            work, "dataset_units", "unit_of_observation",
        ),
        "df_researcher_sector_by_year": _facet_values_by_year(
            work, "researcher_sectors", "researcher_sector",
        ),
        "df_researcher_sector_cooccurrence": sector_matrix,
        "RESEARCHER_SECTOR_EXCLUDED_COUNT": sector_excluded,
        "FACET_PROJECT_COUNT": int(len(work)),
    }
