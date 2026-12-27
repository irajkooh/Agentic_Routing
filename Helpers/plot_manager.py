import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from Helpers.run_ids import create_run_id

import plotly
import plotly.graph_objects as go
from Frontend.visualizations import network_plot


FIGURE_NAMES = [
    "01_network.html",
    "02_capacity_utilization.html",
    "03_demand_served.html",
    "04_route_allocations.html",
    "05_cost_by_od.html",
    "06_mean_travel_time.html",
    "07_flight_delay_risk.html",
    "08_expected_delayed_legs.html",
    "09_model_performance.html",
]
PREVIEW_NAMES = [name.replace(".html", ".svg") for name in FIGURE_NAMES]


def _scenario(state):
    scenario = state.get("scenario", {})
    if hasattr(scenario, "model_dump"):
        scenario = scenario.model_dump()
    scenario = dict(scenario)
    scenario.pop("request", None)
    return scenario


def _network_figure(state):
    loads = {
        row["flight"]: row.get("used", 0)
        for row in state.get("validation", {}).get("capacity", [])
    }
    return network_plot(state.get("airports", []), state.get("flights", []), loads)


def _capacity_figure(state):
    rows = state.get("validation", {}).get("capacity", [])
    fig = go.Figure()
    fig.add_bar(
        x=[row["flight"] for row in rows],
        y=[row["available"] for row in rows],
        name="Available",
    )
    fig.add_bar(
        x=[row["flight"] for row in rows],
        y=[row["used"] for row in rows],
        name="Allocated",
    )
    fig.update_layout(
        title="Capacity utilization",
        barmode="overlay",
        xaxis_tickangle=-45,
        yaxis_title="Seats",
    )
    return fig


def _demand_figure(state):
    demand = state.get("demand", [])
    allocations = state.get("solution", {}).get("allocations", [])
    served = {}
    for allocation in allocations:
        key = f"{allocation['origin']} → {allocation['destination']}"
        served[key] = served.get(key, 0) + allocation["passengers"]
    labels = [f"{row['origin']} → {row['destination']}" for row in demand]
    fig = go.Figure()
    fig.add_bar(x=labels, y=[row["passengers"] for row in demand], name="Demand")
    fig.add_bar(x=labels, y=[served.get(label, 0) for label in labels], name="Served")
    fig.update_layout(title="Demand and passengers served", barmode="group", xaxis_tickangle=-45)
    return fig


def _route_figure(state):
    validation = state.get("validation", {})
    allocations = state.get("solution", {}).get("allocations", [])
    fig = go.Figure()
    if validation.get("valid"):
        labels = [
            f"{row['origin']} → {row['destination']}"
            for row in allocations
        ]
        fig.add_bar(x=labels, y=[row["passengers"] for row in allocations], name="Passengers")
        fig.update_layout(title="Validated route allocations", xaxis_tickangle=-45)
    else:
        fig.add_annotation(
            text="No validated allocation released",
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
            showarrow=False,
        )
        fig.update_layout(title="Route allocations unavailable")
    return fig


def _cost_figure(state):
    allocations = state.get("solution", {}).get("allocations", [])
    labels = [f"{row['origin']} → {row['destination']}" for row in allocations]
    fig = go.Figure(go.Bar(
        x=labels,
        y=[row["cost"] for row in allocations],
        name="Cost per passenger",
    ))
    fig.update_layout(title="Cost by origin-destination", xaxis_tickangle=-45)
    return fig


def _time_figure(state):
    allocations = state.get("solution", {}).get("allocations", [])
    labels = [f"{row['origin']} → {row['destination']}" for row in allocations]
    fig = go.Figure(go.Bar(
        x=labels,
        y=[row["hours"] for row in allocations],
        name="Hours per passenger",
    ))
    fig.update_layout(title="Mean travel time by route", xaxis_tickangle=-45)
    return fig


def _risk_figure(state):
    flights = state.get("flights", [])
    labels = [f"{row['origin']} → {row['destination']}" for row in flights]
    fig = go.Figure(go.Bar(
        x=labels,
        y=[row["risk"] for row in flights],
        name="Delay risk",
    ))
    fig.update_layout(title="Flight delay risk", xaxis_tickangle=-45)
    return fig


def _delayed_legs_figure(state):
    allocations = state.get("solution", {}).get("allocations", [])
    labels = [f"{row['origin']} → {row['destination']}" for row in allocations]
    values = [
        row["risk"] * len(row.get("legs", []))
        for row in allocations
    ]
    fig = go.Figure(go.Bar(
        x=labels,
        y=values,
        name="Expected delayed legs",
    ))
    fig.update_layout(title="Expected delayed legs per passenger", xaxis_tickangle=-45)
    return fig


def _model_figure(state):
    repository = Path(__file__).resolve().parents[1]
    scenario = state.get("scenario")
    predictions_on = bool(getattr(scenario, "use_predictions", False))
    if not predictions_on:
        fig = go.Figure()
        fig.add_annotation(text="Prediction was OFF. Model preparation was skipped for this run.",
                           x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                           font={"size": 15, "color": "#536273"}, align="center")
        fig.update_layout(title="Model preparation status", xaxis={"visible": False},
                          yaxis={"visible": False})
        return fig
    metrics = []
    for model in ("Demand", "Cost", "Risk"):
        path = repository / "Trained-models" / model / "metrics.json"
        if path.exists():
            data = json.loads(path.read_text())
            metric = "roc_auc" if model == "Risk" else "mae"
            if metric in data:
                metrics.append((f"{model} {metric.upper()}", metric, float(data[metric])))
    fig = go.Figure()
    if metrics:
        labels = [label for label, _, _ in metrics]
        values = [value for _, _, value in metrics]
        hover = [f"{metric.upper()}: {value:.3f}" for _, metric, value in metrics]
        fig.add_trace(go.Bar(x=labels, y=values, text=hover, hovertemplate="%{text}<extra></extra>",
                             marker_color=["#168a85", "#4e79a7", "#e39c37"], name="Held-out metric"))
        fig.update_layout(title="Held-out model metrics (MAE lower; ROC-AUC higher)",
                          yaxis_title="Metric value")
    else:
        fig.add_annotation(text="No model metrics are available for this prediction-enabled run.",
                           x=0.5, y=0.5, xref="paper", yref="paper",
                           showarrow=False, font={"size": 15, "color": "#536273"},
                           align="center")
        fig.update_layout(title="Model preparation status", xaxis={"visible": False},
                          yaxis={"visible": False})
    return fig


def _figures(state):
    return [
        _network_figure(state),
        _capacity_figure(state),
        _demand_figure(state),
        _route_figure(state),
        _cost_figure(state),
        _time_figure(state),
        _risk_figure(state),
        _delayed_legs_figure(state),
        _model_figure(state),
    ]


def _write_html(fig, path):
    html = fig.to_html(
        full_html=True,
        include_plotlyjs=False,
        config={
            "responsive": True,
            "modeBarButtonsToAdd": ["zoomIn2d", "zoomOut2d", "resetScale2d"],
        },
    )
    html = html.replace("<head>", '<head><script src="plotly.min.js"></script>', 1)
    path.write_text(html)


def _add_svg_legend_toggles(path):
    """Make Plotly's static SVG legend entries toggle their matching traces."""
    svg = path.read_text(encoding="utf-8")
    if 'class="legend"' not in svg:
        return

    script_start = '<script type="application/ecmascript"><![CDATA['
    if script_start in svg:
        svg = svg[:svg.index(script_start)] + "</svg>"

    # Clickable SVG Viewer decodes embedded SVG text as Latin-1. Keep labels
    # ASCII so route names remain readable and their hit areas stay compact.
    svg = svg.replace("→", "->")

    script = '''<script type="application/ecmascript"><![CDATA[
(function () {
  var legends = document.querySelectorAll('.legend .traces');
  var traces = document.querySelectorAll('.cartesianlayer .trace, .geolayer .trace');
  if (!legends.length || legends.length !== traces.length) return;
  legends.forEach(function (legend, index) {
    var trace = traces[index];
    var label = legend.querySelector('.legendtext');
    var name = label ? label.textContent.trim() : 'series ' + (index + 1);
    legend.setAttribute('role', 'button');
    legend.setAttribute('tabindex', '0');
    legend.setAttribute('aria-label', 'Toggle ' + name);
    legend.setAttribute('aria-pressed', 'true');
    legend.style.cursor = 'pointer';
    legend.style.pointerEvents = 'all';
    function toggle() {
      var visible = trace.getAttribute('data-visible') !== 'false';
      trace.setAttribute('data-visible', visible ? 'false' : 'true');
      trace.style.display = visible ? 'none' : '';
      legend.setAttribute('aria-pressed', visible ? 'false' : 'true');
      legend.style.opacity = visible ? '0.35' : '1';
    }
    legend.addEventListener('click', toggle);
    legend.addEventListener('keydown', function (event) {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        toggle();
      }
    });
  });
})();
]]></script>'''
    svg = svg.replace("</svg>", script + "</svg>", 1)
    path.write_text(svg, encoding="utf-8")


def _write_bundle(directory, figures):
    for fig, html_name, svg_name in zip(figures, FIGURE_NAMES, PREVIEW_NAMES):
        _write_html(fig, directory / html_name)
        svg_path = directory / svg_name
        fig.write_image(svg_path, format="svg", width=1200, height=800, scale=1)
        _add_svg_legend_toggles(svg_path)


def save_run_plots(state, root, kind="optimization", run_id=None):
    """Save a plot bundle under an explicit destination chosen by the caller."""
    output_root = Path(root)
    safe_kind = "".join(char if char.isalnum() or char in "-_" else "-" for char in kind)
    run_directory = output_root / (run_id or create_run_id(safe_kind))
    directory = run_directory / "plots"
    plotly_js = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
    figures = _figures(state)
    solution = state.get("solution", {})
    validation = state.get("validation", {})
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "solver_status": solution.get("status", "UNKNOWN"),
        "validated": bool(validation.get("valid")),
        "scenario": _scenario(state),
        "figures": FIGURE_NAMES,
        "previews": PREVIEW_NAMES,
    }
    zip_path = directory / "plots.zip"

    # A run folder can be removed by external cleanup while Kaleido is
    # rendering. Recreate the unique folder and rebuild the whole bundle once
    # so it cannot be left with only a partial set of reports.
    for attempt in range(2):
        try:
            directory.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(plotly_js, directory / "plotly.min.js")
            _write_bundle(directory, figures)
            (directory / "manifest.json").write_text(json.dumps(manifest, indent=2))
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for name in [*FIGURE_NAMES, *PREVIEW_NAMES, "manifest.json", "plotly.min.js"]:
                    archive.write(directory / name, name)
            break
        except FileNotFoundError:
            if attempt:
                shutil.rmtree(directory, ignore_errors=True)
                raise
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise

    return directory, zip_path
