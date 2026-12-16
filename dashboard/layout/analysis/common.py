"""Layout helpers shared by the Portfolio Analysis sub-tabs."""

from dash import dcc, html
import dash_bootstrap_components as dbc

from dashboard.charts.template import CHART_CONFIG, CHART_HEIGHT
from dashboard.components.chart_tips import chart_wrapper


def analysis_graph(graph_id: str, height: int = CHART_HEIGHT) -> html.Div:
    """A chart wrapper with a fixed graph height that survives re-render."""
    return chart_wrapper(
        dcc.Graph(
            id=graph_id,
            config=CHART_CONFIG,
            responsive=True,
            style={"height": f"{height}px"},
        ),
        graph_id,
        style={"minHeight": f"{height + 8}px"},
    )


def metric_dropdown(dropdown_id: str) -> dbc.Row:
    """The '% of projects' / 'Project count' control used above trend charts."""
    return dbc.Row([
        dbc.Col([
            html.Label("Metric", className="filter-label"),
            dcc.Dropdown(
                id=dropdown_id,
                options=[
                    {"label": "% of projects", "value": "pct"},
                    {"label": "Project count", "value": "count"},
                ],
                value="pct",
                clearable=False,
                searchable=False,
            ),
        ], md=3),
    ], className="mb-2 g-2")
