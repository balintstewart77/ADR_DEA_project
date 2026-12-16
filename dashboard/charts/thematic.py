"""Thematic analysis chart functions."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from dashboard.charts.template import (
    CHART_HEIGHT,
    PARTIAL_YEAR_NOTE_NAME,
    _annotate_partial_year,
    _apply_common,
)
from dashboard.data.deterministic import display_deterministic_value


def make_thematic_trend(
    df_by_year: pd.DataFrame,
    category_col: str,
    colour_map: dict,
    metric_col: str,
    title: str,
    height: int = 480,
    partial_year_info=None,
) -> go.Figure:
    """Multi-line trend chart for a thematic layer (domains or purposes)."""
    fig = go.Figure()
    for cat in df_by_year[category_col].unique():
        sub = df_by_year[df_by_year[category_col] == cat].sort_values("Year")
        fig.add_trace(go.Scatter(
            x=sub["Year"], y=sub[metric_col],
            mode="lines+markers",
            name=cat,
            line=dict(color=colour_map.get(cat, "#999"), width=2.5),
            marker=dict(size=6),
            hovertemplate=(
                f"<b>{cat}</b><br>"
                "%{x}<br>"
                + ("%{y:.1f}%" if metric_col == "pct_of_projects" else "%{y} projects")
                + "<extra></extra>"
            ),
        ))
    yaxis_title = "% of projects" if metric_col == "pct_of_projects" else "Projects"
    fig.update_layout(
        title=title,
        xaxis_title="Year", yaxis_title=yaxis_title,
        xaxis_dtick=1,
        legend=dict(
            orientation="v",
            yanchor="top", y=1,
            xanchor="left", x=1.02,
            font=dict(size=10),
        ),
        margin=dict(r=260),
    )
    _annotate_partial_year(fig, years=df_by_year["Year"].unique(), partial_year_info=partial_year_info)
    return _apply_common(fig, height=height)


def make_thematic_totals_bar(
    df_totals: pd.DataFrame,
    category_col: str,
    colour_map: dict,
    title: str,
    height: int = CHART_HEIGHT,
) -> go.Figure:
    """Horizontal bar chart of total counts for a layer."""
    df_sorted = df_totals.sort_values(["count", category_col], ascending=[True, False])
    colours = [colour_map.get(cat, "#999") for cat in df_sorted[category_col]]
    fig = go.Figure(go.Bar(
        y=df_sorted[category_col],
        x=df_sorted["count"],
        orientation="h",
        marker_color=colours,
        marker_line_width=0,
        hovertemplate="<b>%{y}</b><br>%{x} projects<extra></extra>",
    ))
    fig.update_layout(
        title=title,
        xaxis_title="Projects",
        yaxis_title="",
        yaxis=dict(automargin=True),
        margin=dict(l=220),
    )
    return _apply_common(fig, height=height)


def make_tag_domain_bar(
    df_totals: pd.DataFrame,
    colour_map: dict,
    title: str,
    metric: str = "count",
    height: int = 440,
) -> go.Figure:
    """Tagged-projects-by-domain bar with count / %-of-domain metric.

    The percentage denominator is the number of classified projects carrying
    that domain, so large domains stop dominating purely through size. The
    hover always shows both readings.
    """
    fig = go.Figure()
    if df_totals.empty or "domain" not in df_totals.columns:
        return _apply_common(fig, height=height)
    domain_values = df_totals["domain"].fillna("").astype(str)
    unclear_mask = domain_values == "Unclear from Register Entry"
    excluded_total = 0
    if unclear_mask.any():
        unclear_rows = df_totals.loc[unclear_mask]
        if "domain_total" in unclear_rows.columns and not unclear_rows["domain_total"].empty:
            excluded_total = int(unclear_rows["domain_total"].max())
        elif "count" in unclear_rows.columns:
            excluded_total = int(unclear_rows["count"].sum())
    df_totals = df_totals[~unclear_mask].copy()
    if df_totals.empty:
        return _apply_common(fig, height=height)
    show_pct = metric == "pct"
    value_col = "pct_of_domain" if show_pct else "count"
    df_sorted = df_totals.sort_values(value_col, ascending=True, kind="stable")
    colours = [colour_map.get(domain, "#999") for domain in df_sorted["domain"]]
    customdata = df_sorted[["count", "domain_total", "pct_of_domain"]].to_numpy()
    fig.add_trace(go.Bar(
        y=df_sorted["domain"],
        x=df_sorted[value_col],
        orientation="h",
        marker_color=colours,
        marker_line_width=0,
        customdata=customdata,
        hovertemplate=(
            "<b>%{y}</b><br>"
            "%{customdata[0]} tagged projects of %{customdata[1]} in domain<br>"
            "%{customdata[2]:.1f}% of domain's projects"
            "<extra></extra>"
        ),
    ))
    fig.update_layout(
        title=title,
        xaxis_title="% of domain's projects" if show_pct else "Projects",
        yaxis_title="",
        margin=dict(l=220, b=80),
    )
    if excluded_total:
        fig.add_annotation(
            text=(
                "Excludes 'Unclear from Register Entry' "
                f"(n={excluded_total} projects); its small size distorts percentage views."
            ),
            xref="paper",
            yref="paper",
            x=0,
            y=-0.18,
            showarrow=False,
            xanchor="left",
            yanchor="top",
            font=dict(size=10, color="#7f8c8d"),
        )
    return _apply_common(fig, height=height)


def make_compact_distribution_bar(
    df_totals: pd.DataFrame,
    category_col: str,
    title: str,
    multi_count: bool = False,
    height: int = 280,
) -> go.Figure:
    """Compact horizontal distribution bar for deterministic facet totals."""
    fig = go.Figure()
    if not df_totals.empty and category_col in df_totals.columns and "count" in df_totals.columns:
        df_sorted = df_totals.sort_values("count", ascending=True, kind="stable")
        palette = ["#4c78a8", "#f58518", "#54a24b", "#b279a2", "#72b7b2", "#e45756"]
        colours = [palette[i % len(palette)] for i in range(len(df_sorted))]
        fig.add_trace(go.Bar(
            y=df_sorted[category_col],
            x=df_sorted["count"],
            orientation="h",
            marker_color=colours,
            marker_line_width=0,
            text=df_sorted["count"],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{x} projects<extra></extra>",
        ))
    fig.update_layout(
        title=title,
        xaxis_title="Projects",
        yaxis_title="",
        showlegend=False,
        margin=dict(l=130, r=28, t=92, b=48),
    )
    if multi_count:
        fig.add_annotation(
            text="Multi-count: a project can appear under more than one value.",
            xref="paper",
            yref="paper",
            x=0,
            y=1.08,
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            font=dict(size=10, color="#7f8c8d"),
        )
    return _apply_common(fig, height=height)


SHORT_DOMAIN_LABELS = {
    "Education & Skills": "Education",
    "Labour Market & Employment": "Labour market",
    "Health & Social Care": "Health",
    "Migration & Demographics": "Migration",
    "Business & Productivity": "Business",
    "Crime & Justice": "Crime",
    "Housing & Planning": "Housing",
    "Environment & Agriculture": "Environment",
    "Public Finance & Taxation": "Public finance",
    "Poverty, Wealth & Living Standards": "Poverty & wealth",
    "Data Infrastructure & Methodology": "Data infrastructure",
    "Transport & Infrastructure": "Transport",
}

RECORD_LINKAGE_COLOURS = {
    "Cross-domain": "#e76f51",
    "Within-domain": "#2a9d8f",
    "No record linkage": "#8d99ae",
}


RESEARCHER_SECTOR_COLOURS = {
    "Academic": "#2a9d8f",
    "Government": "#264653",
    "Third-sector": "#e9c46a",
    "Commercial": "#e76f51",
    "Unclassified": "#b0b0b0",
}

ANY_LINKAGE_LABEL = "Any linked data"
ANY_LINKAGE_COLOUR = "#1f7a6f"


def _combined_linkage_frame(df_by_year: pd.DataFrame) -> pd.DataFrame:
    """One series for projects using record linkage of any span.

    Recomputed from the counts rather than by adding the two spans' rounded
    percentages: the three spans partition each period, so the combined share
    is the linked count over the same denominator.
    """
    linked = df_by_year[df_by_year["record_linkage"] != "No record linkage"]
    if linked.empty:
        return linked
    group_cols = [c for c in ("Year", "period_label", "period_date") if c in linked.columns]
    combined = linked.groupby(group_cols, as_index=False, sort=False).agg(
        count=("count", "sum"), total=("total", "max"),
    )
    combined["record_linkage"] = ANY_LINKAGE_LABEL
    combined["pct_of_projects"] = (combined["count"] / combined["total"] * 100).round(1)
    return combined


def make_record_linkage_trend(
    df_by_year: pd.DataFrame,
    metric: str = "pct",
    height: int = 440,
    granularity: str = "year",
    partial_year_info=None,
    view: str = "any",
) -> go.Figure:
    """Linked-data uptake over time.

    The headline view is a single line: the share of each period's projects
    that used record linkage of any span. Splitting it across two lines halves
    the movement the chart has to show, and neither line alone carries the
    uptake story. "Cross- vs within-domain" draws the spans separately.

    "No record linkage" is the remainder in both views and is stated in the
    subtitle rather than drawn: stacking it placed the series carrying the
    story on a moving baseline, where its thickness could not be read against
    the axis.
    """
    fig = go.Figure()
    if df_by_year.empty:
        return _apply_common(fig, height=height)

    metric_col = "pct_of_projects" if metric == "pct" else "count"
    is_quarter = granularity == "quarter" and "period_label" in df_by_year.columns
    x_col = "period_label" if is_quarter else "Year"
    sort_cols = ["period_date"] if is_quarter and "period_date" in df_by_year.columns else ["Year"]
    period_axis_title = "Quarter" if is_quarter else None
    category_order = []
    if is_quarter:
        category_order = (
            df_by_year[["period_label", "period_date"]]
            .drop_duplicates()
            .sort_values("period_date", kind="stable")["period_label"]
            .astype(str)
            .tolist()
        )

    # The final period is incomplete - a part year, or a quarter still subject
    # to publication lag - so it is drawn dotted, not as a downturn.
    partial_year = getattr(partial_year_info, "year", None)
    combined_view = view != "split"
    source = _combined_linkage_frame(df_by_year) if combined_view else df_by_year
    spans = (ANY_LINKAGE_LABEL,) if combined_view else ("Cross-domain", "Within-domain")
    plotted = []
    for linkage in spans:
        sub = source[source["record_linkage"] == linkage].sort_values(sort_cols)
        if sub.empty:
            continue
        xs = sub[x_col].tolist()
        ys = sub[metric_col].tolist()
        colour = RECORD_LINKAGE_COLOURS.get(linkage, ANY_LINKAGE_COLOUR)
        series_name = linkage if combined_view else f"{linkage} linkage"
        if is_quarter or (partial_year is not None and xs and xs[-1] == partial_year):
            split = max(len(xs) - 1, 1)
        else:
            split = len(xs)
        units = "% of projects" if metric == "pct" else " projects"
        value_format = "%{y:.1f}" if metric == "pct" else "%{y}"
        hover = f"<b>{series_name}</b><br>%{{x}}<br>{value_format}{units}<extra></extra>"
        fig.add_trace(go.Scatter(
            x=xs[:split], y=ys[:split], name=series_name, mode="lines+markers",
            line=dict(color=colour, width=3),
            marker=dict(size=9, color=colour, line=dict(color="white", width=2)),
            hovertemplate=hover,
        ))
        if split < len(xs):
            fig.add_trace(go.Scatter(
                x=xs[split - 1:], y=ys[split - 1:], name=series_name,
                mode="lines+markers", showlegend=False,
                line=dict(color=colour, width=3, dash="dot"),
                marker=dict(size=9, color="white", line=dict(color=colour, width=2.5)),
                hovertemplate=hover,
            ))
        plotted.append((linkage, xs[-1], ys[-1], colour))

    # Direct labels, so the series are never identified by colour alone.
    for linkage, x_last, y_last, colour in plotted:
        value = f"{y_last:.0f}%" if metric == "pct" else f"{y_last:,.0f}"
        fig.add_annotation(
            x=x_last, y=y_last, text=f"  <b>{linkage}</b> {value}", showarrow=False,
            xanchor="left", font=dict(color=colour, size=12),
        )

    if metric == "pct":
        subtitle = (
            "Share of that period's accredited projects using record linkage of any span. "
            "The remainder used none."
            if combined_view
            else "Share of that period's accredited projects. The remainder used no record linkage."
        )
    else:
        subtitle = (
            "Accredited projects using record linkage; projects with no linkage are not plotted."
        )
    fig.add_annotation(
        text=subtitle, xref="paper", yref="paper", x=0, y=1.14,
        showarrow=False, xanchor="left", yanchor="bottom",
        font=dict(size=11, color="#4f6274"),
    )

    fig.update_layout(
        title="Use of linked data over time",
        xaxis_title=period_axis_title,
        yaxis_title="% of projects" if metric == "pct" else "Projects",
        xaxis=dict(
            dtick=1 if not is_quarter else None,
            type="category" if is_quarter else None,
            categoryorder="array" if category_order else None,
            categoryarray=category_order if category_order else None,
            tickangle=-35 if is_quarter else 0,
        ),
        yaxis=dict(rangemode="tozero", ticksuffix="%" if metric == "pct" else None),
        # One series is named by its own direct label, so the legend box would
        # only repeat it.
        showlegend=not combined_view,
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0),
        margin=dict(r=200, t=124, b=64),
    )
    if is_quarter and category_order:
        fig.add_annotation(
            text="Latest quarter provisional - publication lag.",
            xref="paper", yref="paper", x=0, y=1.06,
            showarrow=False, xanchor="left", yanchor="bottom",
            font=dict(size=10, color="#7f8c8d"),
        )
    else:
        _annotate_partial_year(
            fig, years=df_by_year["Year"].unique(), partial_year_info=partial_year_info,
        )
        # The shared helper footnotes below the axis, where the direct labels
        # and the asterisked final tick already sit. Move it to the free space
        # opposite the subtitle instead.
        # The combined subtitle is long enough to reach the note on the same
        # line, so it drops to the row the hidden legend would have used.
        note_y = 1.06 if combined_view else 1.14
        for annotation in fig.layout.annotations:
            if annotation.name == PARTIAL_YEAR_NOTE_NAME:
                annotation.update(x=1, y=note_y, xanchor="right", yanchor="bottom")
    return _apply_common(fig, height=height)


def make_domain_linkage_map(df_pairs: pd.DataFrame, height: int = 560) -> go.Figure:
    """Which data domains are linked to which, across linked projects.

    Lower triangle only: the matrix is symmetric, so the upper half would
    repeat every value. Blank cells carry the finding - those domain pairs
    appear in no accredited project.
    """
    fig = go.Figure()
    if df_pairs.empty:
        return _apply_common(fig, height=height)

    involvement: dict = {}
    for row in df_pairs.itertuples():
        for domain in {row.domain_a, row.domain_b}:
            involvement[domain] = involvement.get(domain, 0) + int(row.count)
    order = sorted(involvement, key=lambda domain: (-involvement[domain], domain))
    index = {domain: position for position, domain in enumerate(order)}

    size = len(order)
    z = [[None] * size for _ in range(size)]
    text = [[""] * size for _ in range(size)]
    products = [[""] * size for _ in range(size)]
    diagonal = []
    for row in df_pairs.itertuples():
        i, j = index[row.domain_a], index[row.domain_b]
        lower, upper = max(i, j), min(i, j)
        z[lower][upper] = int(row.count)
        text[lower][upper] = f"{int(row.count):,}"
        label = str(getattr(row, "products", "") or "")
        products[lower][upper] = f"Linked products: {label}" if label else ""
        if row.within_domain:
            diagonal.append(lower)

    labels = [SHORT_DOMAIN_LABELS.get(domain, domain) for domain in order]
    fig.add_trace(go.Heatmap(
        z=z, x=labels, y=labels, text=text, texttemplate="%{text}",
        textfont=dict(size=13),
        colorscale=[[0, "#eaf4f2"], [0.25, "#9ed3cb"], [0.6, "#41a99c"], [1, "#1f7a6f"]],
        customdata=products,
        hovertemplate=(
            "<b>%{y}</b> + <b>%{x}</b><br>%{z} projects"
            "<br>%{customdata}<extra></extra>"
        ),
        xgap=3, ygap=3, zmin=0,
        colorbar=dict(title=dict(text="Projects", side="right"), thickness=12, len=0.6),
    ))
    for position in diagonal:
        fig.add_shape(
            type="rect",
            x0=position - 0.5, x1=position + 0.5,
            y0=position - 0.5, y1=position + 0.5,
            line=dict(color="#2c3e50", width=1.5, dash="dot"),
            fillcolor="rgba(0,0,0,0)",
        )
    fig.add_annotation(
        text=(
            "Blank means no accredited project has linked those two domains. "
            "Dotted cells are linkage inside one domain. Hover a cell for the "
            "linked products behind it."
        ),
        xref="paper", yref="paper", x=0, y=1.07,
        showarrow=False, xanchor="left", yanchor="bottom",
        font=dict(size=11, color="#4f6274"),
    )
    fig.update_layout(
        title="Domain linkage map",
        xaxis=dict(side="bottom", showgrid=False, tickfont=dict(size=11), tickangle=-30),
        yaxis=dict(autorange="reversed", showgrid=False, tickfont=dict(size=11)),
        margin=dict(l=140, r=40, t=112, b=104),
    )
    return _apply_common(fig, height=height)


def make_domain_breadth_trend(
    df_by_period: pd.DataFrame,
    metric: str = "pct",
    height: int = 520,
    granularity: str = "year",
    partial_year_info=None,
    unclear_only_substantive_domains: int = 0,
    explicit_empty_substantive_domains: int = 0,
) -> go.Figure:
    """Record-level substantive-domain breadth, preserving unavailable shares."""
    fig = go.Figure()
    unclear_only_count = int(unclear_only_substantive_domains or 0)
    explicit_empty_count = int(explicit_empty_substantive_domains or 0)
    breadth_order = ["1 domain", "2 domains", "3+ domains"]
    colours = {
        "1 domain": "#2a9d8f",
        "2 domains": "#e9c46a",
        "3+ domains": "#e76f51",
    }
    markers = {"1 domain": "circle", "2 domains": "square", "3+ domains": "diamond"}
    dashes = {"1 domain": "solid", "2 domains": "dash", "3+ domains": "dot"}
    metric_col = "pct_of_eligible" if metric == "pct" else "count"
    is_quarter = granularity == "quarter" and "Quarter" in df_by_period.columns
    x_col = "period_label" if is_quarter else "Year"
    sort_cols = ["period_date"] if "period_date" in df_by_period.columns else ["Year"]
    category_order = []
    if is_quarter and not df_by_period.empty:
        category_order = (
            df_by_period[["period_label", "period_date"]]
            .drop_duplicates()
            .sort_values("period_date", kind="stable")["period_label"]
            .astype(str)
            .tolist()
        )

    for breadth in breadth_order:
        sub = df_by_period.loc[
            df_by_period.get("domain_breadth", pd.Series(dtype=object)).eq(breadth)
        ].sort_values(sort_cols)
        x_values = sub[x_col] if not sub.empty else []
        values = [
            (
                row[metric_col]
                if metric != "pct" or int(row["eligible_denominator"]) > 0
                else None
            )
            for _, row in sub.iterrows()
        ]
        customdata = [
            [int(row["count"]), int(row["eligible_denominator"]), (
                f"{float(row['pct_of_eligible']):.1f}%"
                if pd.notna(row["pct_of_eligible"]) else "Unavailable"
            )]
            for _, row in sub.iterrows()
        ]
        hovertemplates = []
        for _, row in sub.iterrows():
            denominator = int(row["eligible_denominator"])
            count = int(row["count"])
            if denominator == 0:
                eligibility_note = (
                    "Eligibility: no records were eligible in this period; zero is not a "
                    "measured category count."
                )
            elif count == 0:
                eligibility_note = (
                    "Eligibility: eligible records were present; none were assigned to "
                    "this category."
                )
            else:
                eligibility_note = "Eligibility: eligible records were present in this period."
            hovertemplates.append(
                f"<b>{breadth}</b><br>Period: %{{x}}"
                "<br>Accreditation records: %{customdata[0]}"
                "<br>Eligible denominator: %{customdata[1]}"
                "<br>Percentage: %{customdata[2]}"
                f"<br>{eligibility_note}<extra></extra>"
            )
        fig.add_trace(go.Scatter(
            x=x_values,
            y=values,
            name=breadth,
            mode="lines+markers",
            connectgaps=False,
            line=dict(color=colours[breadth], width=2.5, dash=dashes[breadth]),
            marker=dict(color=colours[breadth], symbol=markers[breadth], size=7),
            customdata=customdata,
            hovertemplate=hovertemplates,
        ))

    fig.update_layout(
        xaxis_title="Quarter" if is_quarter else "Accreditation year",
        yaxis_title=(
            "Percentage of records with ≥1 substantive domain"
            if metric == "pct" else "Accreditation records"
        ),
        xaxis=dict(
            dtick=1 if not is_quarter else None,
            type="category" if is_quarter else None,
            categoryorder="array" if category_order else None,
            categoryarray=category_order if category_order else None,
            tickangle=-35 if is_quarter else 0,
        ),
        yaxis=dict(range=[0, 100] if metric == "pct" else None),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0),
        margin=dict(r=24),
    )
    if df_by_period.empty or not df_by_period["eligible_denominator"].gt(0).any():
        fig.add_annotation(
            text="No usable substantive-domain classifications in the selected records.",
            xref="paper", yref="paper", x=0.5, y=0.5,
            showarrow=False, font=dict(size=14, color="#7f8c8d"),
        )
    elif is_quarter:
        partial_year = getattr(partial_year_info, "year", None)
        if partial_year and int(partial_year) in set(df_by_period["Year"]):
            fig.add_annotation(
                text=partial_year_info.note,
                xref="paper", yref="paper", x=1, y=-0.15,
                showarrow=False, font=dict(size=10, color="#7f8c8d"), xanchor="right",
            )
    else:
        _annotate_partial_year(
            fig, years=df_by_period["Year"].unique(), partial_year_info=partial_year_info,
        )
    partial_period_note = partial_year_info and getattr(partial_year_info, "note", None)
    has_partial_period_annotation = False
    if partial_period_note:
        for annotation in fig.layout.annotations or []:
            if annotation.text == partial_period_note or annotation.name == PARTIAL_YEAR_NOTE_NAME:
                annotation.update(y=-0.28, yanchor="top")
                has_partial_period_annotation = True
    if unclear_only_count or explicit_empty_count:
        exclusions = []
        if unclear_only_count:
            record_label = "record" if unclear_only_count == 1 else "records"
            exclusions.append(
                f"{unclear_only_count:,} {record_label} labelled 'Unclear from<br>Register Entry'"
            )
        if explicit_empty_count:
            record_label = "record" if explicit_empty_count == 1 else "records"
            exclusions.append(
                f"{explicit_empty_count:,} {record_label} with an explicit empty<br>domain set"
            )
        total_exclusions = unclear_only_count + explicit_empty_count
        verb = "is" if total_exclusions == 1 else "are"
        fig.add_annotation(
            text=f"{'<br>and '.join(exclusions)}<br>{verb} excluded from the<br>denominator.",
            xref="paper",
            yref="paper",
            x=0,
            y=-0.42 if has_partial_period_annotation else -0.28,
            showarrow=False,
            xanchor="left",
            xshift=-100,
            yanchor="top",
            align="left",
            font=dict(size=10, color="#7f8c8d"),
        )
    fig = _apply_common(fig, height=height)
    # Apply these after the shared helper: the long rotated denominator label
    # and below-plot caveats need dedicated room at responsive widths.
    fig.update_layout(
        title=None,
        margin=dict(l=112, r=24, t=76, b=210),
        yaxis=dict(title=dict(standoff=18), automargin=False),
    )
    return fig


def make_domain_record_linkage_breakdown(
    df_cross: pd.DataFrame,
    metric: str = "pct",
    height: int = 560,
) -> go.Figure:
    """Stacked horizontal domain x record-linkage breakdown."""
    fig = go.Figure()
    linkage_order = ["No record linkage", "Within-domain", "Cross-domain"]
    if df_cross.empty or "domain" not in df_cross.columns:
        return _apply_common(fig, height=height)

    value_cols = [col for col in linkage_order if col in df_cross.columns]
    if not value_cols:
        return _apply_common(fig, height=height)

    work = df_cross.copy()
    work["_total"] = work[value_cols].sum(axis=1)
    work = work.sort_values("_total", ascending=True, kind="stable")
    counts = work[value_cols].astype(float)
    pct = counts.div(work["_total"].replace(0, np.nan), axis=0).fillna(0) * 100
    colours = {
        "No record linkage": "#8d99ae",
        "Within-domain": "#2a9d8f",
        "Cross-domain": "#e76f51",
    }
    for linkage in value_cols:
        x = pct[linkage] if metric == "pct" else counts[linkage]
        customdata = np.stack([counts[linkage], pct[linkage]], axis=-1)
        fig.add_trace(go.Bar(
            y=work["domain"],
            x=x,
            name=linkage,
            orientation="h",
            marker_color=colours.get(linkage, "#999999"),
            customdata=customdata,
            hovertemplate=(
                f"<b>%{{y}}</b><br>{linkage}<br>"
                "%{customdata[0]:.0f} projects<br>"
                "%{customdata[1]:.1f}% of domain"
                "<extra></extra>"
            ),
        ))

    fig.update_layout(
        title="Domain by Record Linkage",
        xaxis_title="% of domain projects" if metric == "pct" else "Projects",
        yaxis_title="",
        barmode="stack",
        xaxis=dict(range=[0, 100] if metric == "pct" else None),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.03,
            xanchor="left",
            x=0,
        ),
        margin=dict(l=230, r=80, t=112, b=56),
    )
    return _apply_common(fig, height=height)


def make_researcher_sector_cooccurrence(
    matrix: pd.DataFrame,
    excluded_count: int = 0,
    height: int = 500,
) -> go.Figure:
    """Lower-triangle researcher-sector co-occurrence heatmap."""
    fig = go.Figure()
    caption = (
        "Diagonal = projects with researchers from only that sector.<br>"
        "Projects with unmapped (unclassified) organisations are excluded from this figure.<br>"
        f"Excluded projects: {excluded_count:,}."
    )
    if matrix.empty:
        fig.update_layout(
            title="Researcher Sector Co-occurrence",
            margin=dict(l=120, r=80, t=130, b=70),
        )
        fig.add_annotation(
            text=caption,
            xref="paper",
            yref="paper",
            x=0,
            y=1.12,
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            font=dict(size=11, color="#7f8c8d"),
        )
        return _apply_common(fig, height=height)

    sectors = list(matrix.index)
    display_sectors = [display_deterministic_value(sector) for sector in sectors]
    counts = matrix.loc[sectors, sectors].to_numpy(dtype=float)
    lower_mask = np.tri(len(sectors), dtype=bool)
    z = counts.copy()
    z[~lower_mask] = np.nan
    z_hi = np.nanmax(z) if np.isfinite(z).any() else 0

    annotations = []
    for i, row_sector in enumerate(sectors):
        for j, col_sector in enumerate(sectors):
            if not lower_mask[i][j] or not np.isfinite(z[i][j]):
                continue
            value = int(z[i][j])
            if value == 0:
                continue
            annotations.append(dict(
                x=display_deterministic_value(col_sector),
                y=display_deterministic_value(row_sector),
                text=str(value),
                showarrow=False,
                font=dict(size=12, color="white" if value > z_hi * 0.55 else "#2c3e50"),
            ))

    fig.add_trace(go.Heatmap(
        z=z,
        x=display_sectors,
        y=display_sectors,
        colorscale="Tealgrn",
        showscale=True,
        hoverongaps=False,
        colorbar=dict(title="Projects"),
        hovertemplate="<b>%{y}</b> × <b>%{x}</b><br>%{z:.0f} projects<extra></extra>",
    ))
    fig.update_layout(
        title="Researcher Sector Co-occurrence",
        annotations=annotations,
        xaxis=dict(side="bottom", tickangle=-25, automargin=True),
        yaxis=dict(autorange="reversed", automargin=True),
        margin=dict(l=120, r=80, t=130, b=70),
    )
    fig.add_annotation(
        text=caption,
        xref="paper",
        yref="paper",
        x=0,
        y=1.12,
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        font=dict(size=11, color="#7f8c8d"),
    )
    return _apply_common(fig, height=height)


def make_latent_demand_cooccurrence(
    cooc: pd.DataFrame,
    served_pairs: frozenset,
    metric: str = "count",
    height: int | None = None,
) -> go.Figure:
    """Domain co-occurrence over NO-LINKAGE projects, with served-pair overlay.

    MIXED-LAYER figure: domains are LLM-inferred (unvalidated), the no-linkage
    filter is deterministic. ``served_pairs`` is a set of frozenset domain
    pairs covered by an existing linked product's component domains; those
    cells get a coloured outline. The diagonal (single-domain projects) is
    excluded — the object of interest is pairs. ``metric`` mirrors
    ``make_domain_cooccurrence``: counts or row-wise share P(column | row).
    """
    if cooc.empty:
        return _apply_common(go.Figure(), height=height or 620)
    domains = list(cooc.index)
    if height is None:
        height = 240 + 44 * len(domains)
    counts = cooc.to_numpy(dtype=float).copy()
    np.fill_diagonal(counts, np.nan)
    domain_totals = cooc.attrs.get("domain_totals", {})
    totals = np.array([
        float(domain_totals.get(domain, np.nansum(counts[i])))
        for i, domain in enumerate(domains)
    ])
    pct = np.divide(counts * 100, totals[:, None], out=np.full_like(counts, np.nan), where=totals[:, None] != 0)

    show_pct = metric == "pct"
    z = pct if show_pct else counts
    z_hi = np.nanmax(z) if np.isfinite(z).any() else 0

    annotations = []
    hovertext = []
    served_marker_x = []
    served_marker_y = []
    for i, yd in enumerate(domains):
        hover_row = []
        for j, xd in enumerate(domains):
            if i == j:
                hover_row.append(f"<b>{yd}</b><br>Diagonal excluded - pairs only")
                continue
            served = frozenset((yd, xd)) in served_pairs
            if served:
                served_marker_x.append(j + 0.32)
                served_marker_y.append(i)
            cell_count = counts[i][j]
            cell_pct = pct[i][j]
            served_note = (
                "Served by an existing linked product"
                if served else "Not served by any linked product"
            )
            hover_row.append(
                f"<b>{yd}</b> + <b>{xd}</b><br>"
                f"{cell_count:.0f} no-linkage projects carry both<br>"
                f"{cell_pct:.0f}% of {yd}<br>{served_note}"
            )
            val = z[i][j]
            if not np.isfinite(val) or val == 0:
                continue
            text = f"{cell_pct:.0f}%" if show_pct else str(int(cell_count))
            annotations.append(dict(
                x=j, y=i, text=text, showarrow=False,
                font=dict(size=10, color="white" if val > z_hi * 0.55 else "#2c3e50"),
            ))
        hovertext.append(hover_row)

    fig = go.Figure(go.Heatmap(
        z=z, x=list(range(len(domains))), y=list(range(len(domains))), text=hovertext,
        colorscale="Purples", showscale=True, hoverongaps=False,
        colorbar=dict(title="% of row domain" if show_pct else "Projects"),
        hovertemplate="%{text}<extra></extra>",
    ))
    fig.add_trace(go.Scatter(
        x=served_marker_x,
        y=served_marker_y,
        mode="markers",
        marker=dict(
            symbol="circle",
            size=9,
            color="#00bcd4",
            line=dict(color="#12343b", width=1.4),
        ),
        name="● = domain-pair served by an existing linked product",
        hoverinfo="skip",
        showlegend=True,
    ))
    fig.update_layout(
        title="Latent Cross-Domain Demand (projects without record linkage)",
        annotations=annotations,
        xaxis=dict(
            side="bottom",
            tickangle=-35,
            automargin=True,
            tickmode="array",
            tickvals=list(range(len(domains))),
            ticktext=domains,
            range=[-0.5, len(domains) - 0.5],
        ),
        yaxis=dict(
            tickmode="array",
            tickvals=list(range(len(domains))),
            ticktext=domains,
            range=[len(domains) - 0.5, -0.5],
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom", y=1.10,
            xanchor="left", x=0,
        ),
        margin=dict(l=240, t=150, b=190),
    )
    fig.add_annotation(
        text="Diagonal (single-domain projects) excluded — the object of interest is domain pairs.",
        xref="paper",
        yref="paper",
        x=0,
        y=1.06,
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        font=dict(size=11, color="#7f8c8d"),
    )
    return _apply_common(fig, height=height)


def make_cross_heatmap(
    df_cross: pd.DataFrame,
    row_col: str,
    title: str,
    colorscale: list | str = "Tealgrn",
    height: int = 380,
    metric: str = "count",
) -> go.Figure:
    """Annotated cross-tab heatmap.

    ``metric`` ("count" | "pct") sets the in-cell value and the colour basis.
    Percentages are row-wise — each cell as a share of its row (domain) total —
    and the hover always shows both the absolute count and that row percentage.
    """
    row_labels = df_cross[row_col].tolist()
    value_cols = [c for c in df_cross.columns if c != row_col]
    counts = df_cross[value_cols].to_numpy(dtype=float)
    row_totals = counts.sum(axis=1, keepdims=True)
    pct = np.divide(counts * 100, row_totals, out=np.zeros_like(counts), where=row_totals != 0)

    show_pct = metric == "pct"
    z = pct if show_pct else counts
    customdata = np.dstack([counts, pct])  # per cell: [count, row %]
    z_hi = z.max() if z.size else 0

    annotations = []
    for i, label in enumerate(row_labels):
        for j, col in enumerate(value_cols):
            text = f"{pct[i][j]:.0f}%" if show_pct else str(int(counts[i][j]))
            annotations.append(dict(
                x=col, y=label,
                text=text,
                showarrow=False,
                font=dict(
                    size=11,
                    color="white" if z[i][j] > z_hi * 0.55 else "#2c3e50",
                ),
            ))

    fig = go.Figure(go.Heatmap(
        z=z,
        x=value_cols,
        y=row_labels,
        customdata=customdata,
        colorscale=colorscale,
        showscale=True,
        colorbar=dict(title="% of domain" if show_pct else "Projects"),
        hovertemplate=(
            "<b>%{y}</b> × <b>%{x}</b><br>"
            "%{customdata[0]:.0f} projects<br>"
            "%{customdata[1]:.0f}% of %{y}"
            "<extra></extra>"
        ),
    ))
    fig.update_layout(
        title=title,
        annotations=annotations,
        xaxis=dict(side="bottom", tickangle=-35, automargin=True),
        yaxis=dict(autorange="reversed"),
        margin=dict(l=220, b=165),
    )
    return _apply_common(fig, height=height)


def make_domain_cooccurrence(
    cooc: pd.DataFrame,
    metric: str = "count",
    colorscale: list | str = "Greens",
    height: int | None = None,
) -> go.Figure:
    """Domain x domain co-occurrence heatmap.

    ``cooc`` is a square matrix whose diagonal holds projects with only that
    domain and whose off-diagonal cells hold the number of projects carrying both
    domains. ``metric`` ("count" | "pct") switches cells between counts and the
    row-wise share P(column | row), using total row-domain projects supplied in
    ``cooc.attrs["domain_totals"]`` where available. The hover shows both.
    """
    if cooc.empty:
        return _apply_common(go.Figure(), height=height or 620)
    domains = list(cooc.index)
    if height is None:
        # tall enough that every domain row labels without Plotly thinning them
        height = 240 + 44 * len(domains)
    counts = cooc.to_numpy(dtype=float)
    domain_totals = cooc.attrs.get("domain_totals", {})
    totals = np.array([
        float(domain_totals.get(domain, counts[i].sum()))
        for i, domain in enumerate(domains)
    ])
    pct = np.divide(counts * 100, totals[:, None], out=np.zeros_like(counts), where=totals[:, None] != 0)

    show_pct = metric == "pct"
    z = pct if show_pct else counts
    z_hi = np.nanmax(z) if np.isfinite(z).any() else 0

    annotations = []
    hovertext = []
    for i, yd in enumerate(domains):
        hover_row = []
        for j, xd in enumerate(domains):
            val = z[i][j]
            cell_count = counts[i][j]
            cell_pct = pct[i][j]
            if i == j:
                hover_row.append(
                    f"<b>{yd}</b><br>"
                    f"{cell_count:.0f} projects with only this domain<br>"
                    f"{cell_pct:.0f}% of {yd}"
                )
            else:
                hover_row.append(
                    f"<b>{yd}</b> + <b>{xd}</b><br>"
                    f"{cell_count:.0f} projects carry both<br>"
                    f"{cell_pct:.0f}% of {yd}"
                )
            if not np.isfinite(val) or val == 0:
                continue
            text = f"{cell_pct:.0f}%" if show_pct else str(int(cell_count))
            annotations.append(dict(
                x=xd, y=yd, text=text, showarrow=False,
                font=dict(size=10, color="white" if val > z_hi * 0.55 else "#2c3e50"),
            ))
        hovertext.append(hover_row)

    fig = go.Figure(go.Heatmap(
        z=z, x=domains, y=domains, text=hovertext,
        colorscale=colorscale, showscale=True, hoverongaps=False,
        colorbar=dict(title="% of row domain" if show_pct else "Projects"),
        hovertemplate="%{text}<extra></extra>",
    ))
    fig.update_layout(
        title="Domain Co-occurrence",
        annotations=annotations,
        xaxis=dict(side="bottom", tickangle=-35, automargin=True, tickmode="linear", tick0=0, dtick=1),
        yaxis=dict(autorange="reversed", tickmode="linear", tick0=0, dtick=1),
        margin=dict(l=240, t=132, b=190),
    )
    fig.add_annotation(
        text="Diagonal = projects with only that domain.",
        xref="paper",
        yref="paper",
        x=0,
        y=1.10,
        showarrow=False,
        xanchor="left",
        yanchor="bottom",
        font=dict(size=11, color="#7f8c8d"),
    )
    return _apply_common(fig, height=height)
