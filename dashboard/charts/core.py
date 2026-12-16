"""Core chart functions: quarterly, yearly, SRS."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from dashboard.charts.template import _apply_common, _annotate_partial_year, partial_years
from dashboard.config import PRIMARY_BAR, SECONDARY_BAR


def make_quarterly_chart(df: pd.DataFrame) -> go.Figure:
    counts = (
        df.groupby("quarter_date")["Project ID"]
        .count()
        .reset_index()
        .rename(columns={"Project ID": "Projects"})
    )
    fig = px.bar(
        counts, x="quarter_date", y="Projects",
        title="New DEA-Accredited Register Entries by Quarter",
        labels={"quarter_date": "Quarter", "Projects": "New retained entries"},
        color_discrete_sequence=[PRIMARY_BAR],
    )
    fig.update_layout(xaxis_tickformat="%b %Y", bargap=0.15)
    fig.update_traces(
        marker_line_width=0,
        hovertemplate="<b>%{x|%b %Y}</b><br>%{y} retained entries<extra></extra>",
    )
    return _apply_common(fig)


def make_yearly_chart(df: pd.DataFrame, partial_year_info=None) -> go.Figure:
    yearly = df.groupby("Year")["Project ID"].count().reset_index()
    yearly.columns = ["Year", "Projects"]
    # Use a lighter colour for partial years (the register's first and last)
    partial = partial_years(partial_year_info)
    colours = ["#f4a582" if yr in partial else SECONDARY_BAR for yr in yearly["Year"]]
    fig = go.Figure(go.Bar(
        x=yearly["Year"], y=yearly["Projects"],
        marker_color=colours,
        marker_line_width=0,
        hovertemplate="<b>%{x}</b><br>%{y} retained entries<extra></extra>",
    ))
    fig.update_layout(
        title="New DEA Register Entries by Year",
        xaxis_title="Year", yaxis_title="Retained entries",
        bargap=0.25, xaxis_dtick=1,
    )
    _annotate_partial_year(fig, years=yearly["Year"], partial_year_info=partial_year_info)
    return _apply_common(fig)


# Short names for the pie's outside labels; the full name stays in the hover.
SRS_SHORT_LABELS = {
    "ONS Secure Research Service (SRS)": "ONS SRS",
    "UK Data Service (UKDS)": "UK Data Service",
    "Northern Ireland Statistics and Research Agency (NISRA)": "NISRA",
    "Integrated Data Service (IDS)": "Integrated Data Service",
}
SRS_COLOURS = ["#2a9d8f", "#264653", "#e9c46a", "#e76f51", "#f4a261",
               "#606c38", "#457b9d", "#bc6c25", "#8d99ae"]


def _share_label(share: float) -> str:
    """Whole-number percentage, with '<1%' rather than '0%' for tiny slices."""
    return "<1%" if 0 < share < 0.005 else f"{share:.0%}"


def make_srs_chart(df: pd.DataFrame) -> go.Figure:
    srs = (
        df["Secure Research Service"]
        .str.strip()
        .replace("", pd.NA)
        .dropna()
        .value_counts()
        .reset_index()
    )
    srs.columns = ["SRS", "Count"]
    shares = srs["Count"] / srs["Count"].sum()
    labels = [
        f"{SRS_SHORT_LABELS.get(name, name)} {_share_label(share)}"
        for name, share in zip(srs["SRS"], shares)
    ]

    # Labels sit outside the circle at one size, joined to small slices by a
    # line where they have to move to avoid overlapping.
    fig = go.Figure(go.Pie(
        name="",
        labels=srs["SRS"],
        values=srs["Count"],
        text=labels,
        textinfo="text",
        textposition="outside",
        outsidetextfont=dict(size=12),
        automargin=True,
        sort=True,
        direction="clockwise",
        rotation=90,
        marker=dict(colors=SRS_COLOURS[: len(srs)]),
        hovertemplate="<b>%{label}</b><br>%{value} projects (%{percent:.1%})<extra></extra>",
    ))
    fig.update_layout(
        title="Projects by Trusted Research Environment Provider",
        showlegend=False,
        margin=dict(l=8, r=8, t=56, b=8),
    )
    return _apply_common(fig)
