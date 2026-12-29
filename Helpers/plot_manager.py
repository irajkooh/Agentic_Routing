import json
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from Helpers.run_ids import create_run_id

import plotly
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from Frontend.visualizations import network_plot
from Backend.baseline_engine import shortest_hop_first, compare_allocations


FIGURE_NAMES = [
    "01_network.html",
    "02_capacity_utilization.html",
    "03_demand_served.html",
    "04_route_allocations.html",
    "05_cost_by_od.html",
    "06_mean_travel_time.html",
    "07_flight_delay_risk.html",
    "08_expected_delayed_legs.html",
    "09_optimizer_vs_baseline.html",
]
PREVIEW_NAMES = [name.replace(".html", ".svg") for name in FIGURE_NAMES]
MODEL_FIGURE_NAME = "10_model_performance.html"
MODEL_PREVIEW_NAME = "10_model_performance.svg"
MODEL_ROOT = Path(__file__).resolve().parents[1] / "Trained-models"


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


def comparison_table_rows(comparison):
    """Return user-facing exact values and changes for the comparison table."""
    baseline = comparison["baseline"]
    optimized = comparison["optimized"]
    specs = [
        ("Passengers served", "served", ",.0f", ""),
        ("Service rate", "service_rate_pct", ".1f", "%"),
        ("Total cost", "total_cost", ",.2f", "$"),
        ("Mean journey time", "mean_hours", ".2f", " h"),
        ("Expected delayed legs", "expected_delayed_legs", ",.2f", ""),
        ("Weighted objective", "weighted_objective", ",.5f", ""),
    ]
    rows = []
    for label, key, fmt, suffix in specs:
        before, after = baseline[key], optimized[key]
        if key == "service_rate_pct":
            change = f"{after - before:+.1f} pp"
        else:
            value_change = f"{after - before:+{fmt}}"
            change = f"{suffix}{value_change}" if key == "total_cost" else f"{value_change}{suffix}"
        before_text = f"{suffix}{before:{fmt}}" if key == "total_cost" else f"{before:{fmt}}{suffix}"
        after_text = f"{suffix}{after:{fmt}}" if key == "total_cost" else f"{after:{fmt}}{suffix}"
        rows.append([label, before_text, after_text, change])
    return rows


def _comparison_figure(state):
    comparison = state.get("comparison")
    fig = make_subplots(
        rows=2, cols=1, specs=[[{"type": "xy"}], [{"type": "table"}]],
        row_heights=[0.48, 0.52], vertical_spacing=0.12,
        subplot_titles=("Change from baseline · positive means improvement", "Exact KPI values"),
    )
    if not comparison:
        fig.add_annotation(text="Comparison data is unavailable for this run.", x=0.5, y=0.75,
                           xref="paper", yref="paper", showarrow=False)
        fig.update_layout(title="Optimizer vs baseline", xaxis={"visible": False},
                          yaxis={"visible": False})
        return fig
    before, after = comparison["baseline"], comparison["optimized"]
    items = [
        ("Service rate (pp)", "service_rate_pct"),
        ("Total cost (%)", "total_cost"),
        ("Mean journey time (%)", "mean_hours"),
        ("Expected delayed legs (%)", "expected_delayed_legs"),
    ]
    labels, changes, hovers = [], [], []
    for label, key in items:
        old, new = before[key], after[key]
        if key == "service_rate_pct":
            change = new - old
        else:
            change = ((old - new) / old * 100) if old else (0 if new == 0 else -100)
        labels.append(label)
        changes.append(change)
        value_unit = {
            "service_rate_pct": "%", "total_cost": "$",
            "mean_hours": " h", "expected_delayed_legs": " legs",
        }[key]
        change_unit = " pp" if key == "service_rate_pct" else "%"
        hovers.append(f"Baseline: {old:,.2f}{value_unit}<br>Optimized: {new:,.2f}{value_unit}<br>Change: {change:+.2f}{change_unit}")
    colors = ["#168a85" if value >= 0 else "#d45b55" for value in changes]
    fig.add_trace(go.Bar(
        x=changes, y=labels, orientation="h", marker_color=colors,
        customdata=hovers, hovertemplate="%{customdata}<extra></extra>",
        name="Optimizer change",
    ), row=1, col=1)
    fig.add_shape(type="line", x0=0, x1=0, y0=0, y1=1, xref="x", yref="y domain",
                  line={"color": "#64748b", "width": 1})
    rows = comparison_table_rows(comparison)
    fig.add_trace(go.Table(
        header={"values": ["Metric", "Baseline", "Optimized", "Change"],
                "fill_color": "#e7eef3", "align": "left"},
        cells={"values": list(zip(*rows)), "fill_color": "white", "align": "left",
               "height": 27},
    ), row=2, col=1)
    fig.update_xaxes(title_text="Improvement (%) · service shown in percentage points", row=1, col=1)
    fig.update_layout(
        title="Optimizer vs shortest-hop-first baseline",
        height=640, margin={"t": 90, "b": 40, "l": 50, "r": 30},
        showlegend=False,
        hoverlabel={"align": "left"},
    )
    return fig


def _model_figure(state):
    scenario = state.get("scenario")
    predictions_on = (scenario.get("use_predictions", False) if isinstance(scenario, dict)
                      else bool(getattr(scenario, "use_predictions", False)))
    fig = go.Figure()
    if not predictions_on:
        fig.add_annotation(
            text="Prediction mode was OFF. Model checks and evaluation were skipped, so this run has no model-performance metrics.",
            x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
            font={"size": 15, "color": "#536273"}, align="center",
        )
        fig.update_layout(title="Model performance unavailable", xaxis={"visible": False},
                          yaxis={"visible": False})
        return fig
    metrics = []
    for model in ("Demand", "Cost", "Risk"):
        path = MODEL_ROOT / model / "metrics.json"
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            metric = "roc_auc" if model == "Risk" else "mae"
            if metric in data:
                metrics.append((model, metric, float(data[metric])))
    if metrics:
        labels = [name for name, _, _ in metrics]
        values = [value for _, _, value in metrics]
        hover = [f"{metric.upper()}: {value:.3f}" for _, metric, value in metrics]
        fig.add_trace(go.Bar(
            x=labels, y=values, text=hover, hovertemplate="%{text}<extra></extra>",
            marker_color=["#168a85", "#4e79a7", "#e39c37"], name="Held-out metric",
        ))
        fig.update_layout(title="Held-out model metrics (MAE lower; ROC-AUC higher)",
                          yaxis_title="Metric value")
    else:
        fig.add_annotation(text="No held-out model metrics are available for this prediction-enabled run.",
                           x=0.5, y=0.5, xref="paper", yref="paper", showarrow=False,
                           font={"size": 15, "color": "#536273"}, align="center")
        fig.update_layout(title="Model performance unavailable", xaxis={"visible": False},
                          yaxis={"visible": False})
    return fig


def _figures(state):
    figures = [
        _network_figure(state),
        _capacity_figure(state),
        _demand_figure(state),
        _route_figure(state),
        _cost_figure(state),
        _time_figure(state),
        _risk_figure(state),
        _delayed_legs_figure(state),
        _comparison_figure(state),
    ]
    scenario = state.get("scenario")
    predictions_on = (scenario.get("use_predictions", False) if isinstance(scenario, dict)
                      else bool(getattr(scenario, "use_predictions", False)))
    if predictions_on:
        figures.append(_model_figure(state))
    return figures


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
    names = [*FIGURE_NAMES]
    previews = [*PREVIEW_NAMES]
    if len(figures) > len(FIGURE_NAMES):
        names.append(MODEL_FIGURE_NAME)
        previews.append(MODEL_PREVIEW_NAME)
    for fig, html_name, svg_name in zip(figures, names, previews):
        _write_html(fig, directory / html_name)
        svg_path = directory / svg_name
        fig.write_image(svg_path, format="svg", width=1200, height=800, scale=1)
        _add_svg_legend_toggles(svg_path)


def save_run_plots(state, root, kind="optimization", run_id=None):
    """Save a plot bundle under an explicit destination chosen by the caller."""
    state = dict(state)
    if (not state.get("comparison") and state.get("validation", {}).get("valid")
            and state.get("routes") is not None):
        baseline = shortest_hop_first(state["routes"], state["demand"], state["flights"])
        state["comparison"] = compare_allocations(
            state["solution"].get("allocations", []), baseline, state["demand"]
        )
    output_root = Path(root)
    safe_kind = "".join(char if char.isalnum() or char in "-_" else "-" for char in kind)
    run_directory = output_root / (run_id or create_run_id(safe_kind))
    directory = run_directory / "plots"
    plotly_js = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
    figures = _figures(state)
    figure_names = [*FIGURE_NAMES]
    preview_names = [*PREVIEW_NAMES]
    if len(figures) > len(FIGURE_NAMES):
        figure_names.append(MODEL_FIGURE_NAME)
        preview_names.append(MODEL_PREVIEW_NAME)
    solution = state.get("solution", {})
    validation = state.get("validation", {})
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "solver_status": solution.get("status", "UNKNOWN"),
        "validated": bool(validation.get("valid")),
        "scenario": _scenario(state),
        "figures": figure_names,
        "previews": preview_names,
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
                for name in [*figure_names, *preview_names, "manifest.json", "plotly.min.js"]:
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
