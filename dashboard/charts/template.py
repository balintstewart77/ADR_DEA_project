"""Plotly template and shared chart helpers."""

import plotly.graph_objects as go
import plotly.io as pio


# Shared template for all charts -- consistent look with minimal clutter
_template = go.layout.Template(
    layout=go.Layout(
        font=dict(
            family='-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
            size=13,
            color="#2c3e50",
        ),
        title=dict(
            font=dict(size=15, color="#2c3e50"),
            x=0.01, xanchor="left",
            y=0.97, yanchor="top",
            yref="container",
        ),
        plot_bgcolor="white",
        paper_bgcolor="white",
        margin=dict(l=56, r=24, t=80, b=48),
        xaxis=dict(
            gridcolor="#ecf0f1",
            linecolor="#bdc3c7",
            linewidth=1,
            showgrid=True,
            zeroline=False,
        ),
        yaxis=dict(
            gridcolor="#ecf0f1",
            linecolor="#bdc3c7",
            linewidth=1,
            showgrid=True,
            zeroline=False,
        ),
        legend=dict(
            bgcolor="rgba(255,255,255,0.85)",
            bordercolor="#ecf0f1",
            borderwidth=1,
            font=dict(size=11),
            orientation="h",
            yanchor="bottom", y=1.08,
            xanchor="left", x=0,
        ),
        hoverlabel=dict(
            bgcolor="white",
            bordercolor="#bdc3c7",
            font_size=12,
        ),
    )
)
pio.templates["dea"] = _template
pio.templates.default = "dea"

CHART_HEIGHT = 400
CHART_CONFIG = {"displayModeBar": False}


def _apply_common(fig: go.Figure, height: int = CHART_HEIGHT) -> go.Figure:
    """Apply shared styling to any figure."""
    fig.update_layout(height=height)
    return fig


def annotate_empty(fig: go.Figure, is_empty: bool) -> go.Figure:
    """Give filtered charts an explicit, non-numeric empty state."""
    if not is_empty:
        return fig
    fig.add_annotation(
        text="No projects match the selected filters.",
        xref="paper", yref="paper", x=0.5, y=0.5,
        showarrow=False,
        font=dict(size=14, color="#7f8c8d"),
    )
    return fig


PARTIAL_YEAR_NOTE_NAME = "partial-year-note"


def partial_years(partial_year_info) -> set[int]:
    """The years the register covers only in part: its first and/or its last."""
    if not partial_year_info:
        return set()
    return {
        int(year)
        for year in (partial_year_info.year, getattr(partial_year_info, "start_year", None))
        if year
    }


def partial_year_note(partial_year_info, years=None) -> str:
    """Footnote for the partial years among ``years`` (all of them if None)."""
    shown = partial_years(partial_year_info)
    if years is not None:
        shown &= {int(year) for year in years}
    parts = []
    if getattr(partial_year_info, "start_year", None) in shown:
        parts.append(partial_year_info.start_note)
    if partial_year_info and partial_year_info.year in shown:
        parts.append(partial_year_info.note)
    # One asterisk for the whole footnote: "* 2019 ...; 2026 ...".
    return "; ".join([parts[0], *(part.removeprefix("* ") for part in parts[1:])]) if parts else ""


def _annotate_partial_year(fig: go.Figure, years=None, partial_year_info=None) -> go.Figure:
    """Asterisk the x-ticks of partial years and footnote them.

    The footnote is named PARTIAL_YEAR_NOTE_NAME so charts can reposition it.
    """
    partial = partial_years(partial_year_info)
    if not partial:
        return fig
    if years is not None:
        tickvals = sorted(years)
        if not partial & set(tickvals):
            return fig
        ticktext = [f"{yr}*" if yr in partial else str(yr) for yr in tickvals]
        fig.update_xaxes(tickvals=tickvals, ticktext=ticktext)
    fig.add_annotation(
        name=PARTIAL_YEAR_NOTE_NAME,
        text=partial_year_note(partial_year_info, years),
        xref="paper", yref="paper",
        x=1, y=-0.12, showarrow=False,
        font=dict(size=10, color="#7f8c8d"),
        xanchor="right",
    )
    return fig


def _metric_labels(metric_mode: str) -> tuple[str, str]:
    if metric_mode == "requests":
        return "Dataset access requests", "requests"
    return "Distinct projects", "projects"
