import pandas as pd
import plotly.graph_objects as go


AIRPORTS = {
    "ORD": {"city": "Chicago", "role": "source", "lat": 41.9786, "lon": -87.9048},
    "JFK": {"city": "New York", "role": "source", "lat": 40.6413, "lon": -73.7781},
    "BOS": {"city": "Boston", "role": "source", "lat": 42.3656, "lon": -71.0096},
    "ATL": {"city": "Atlanta", "role": "hub", "lat": 33.6407, "lon": -84.4277},
    "DFW": {"city": "Dallas", "role": "hub", "lat": 32.8998, "lon": -97.0403},
    "LAX": {"city": "Los Angeles", "role": "destination", "lat": 33.9416, "lon": -118.4085},
    "SFO": {"city": "San Francisco", "role": "destination", "lat": 37.6213, "lon": -122.3790},
    "SEA": {"city": "Seattle", "role": "destination", "lat": 47.4502, "lon": -122.3088},
}
ROLE_COLORS = {"source": "#2563eb", "hub": "#d97706", "destination": "#0f766e"}


def _airport_frame(airports):
    if isinstance(airports, pd.DataFrame):
        frame = airports.copy()
        for field in ("city", "role", "lat", "lon"):
            if field not in frame:
                frame[field] = frame.airport.map(lambda code: AIRPORTS.get(code, {}).get(field))
        return frame
    return pd.DataFrame([
        {"airport": code, **AIRPORTS[code]} for code in airports if code in AIRPORTS
    ])


def network_plot(airports, flights, loads=None):
    """Map synthetic US airports and flight legs at their geographic locations."""
    loads = loads or {}
    airport_frame = _airport_frame(airports)
    locations = airport_frame.set_index("airport").to_dict("index")
    fig = go.Figure()
    flight_traces = []
    for flight in flights:
        origin, destination = flight["origin"], flight["destination"]
        if origin not in locations or destination not in locations:
            continue
        start, end = locations[origin], locations[destination]
        capacity = flight.get("available", flight.get("capacity", 0))
        used = loads.get(f"{origin} → {destination}", 0)
        utilization = used / max(1, capacity)
        flight_traces.append(go.Scattergeo(
            lat=[start["lat"], end["lat"]], lon=[start["lon"], end["lon"]],
            mode="lines", line={"width": 1.3 + 4 * utilization,
                                "color": "#0f766e" if used else "#94a3b8"},
            text=[f"{origin} → {destination}: {used}/{capacity} seats"] * 2,
            hoverinfo="text", showlegend=False, name=f"{origin} → {destination}",
        ))
    for role, color in ROLE_COLORS.items():
        subset = airport_frame[airport_frame.role == role]
        if subset.empty:
            continue
        fig.add_trace(go.Scattergeo(
            lat=subset.lat, lon=subset.lon,
            text=subset.airport, mode="markers+text", textposition="top center",
            marker={"size": 11, "color": color, "line": {"color": "white", "width": 1}},
            name=role.title(),
            hovertext=[f"{row.airport} · {row.city}" for row in subset.itertuples()],
            hoverinfo="text",
        ))
    for trace in flight_traces:
        fig.add_trace(trace)
    fig.update_layout(
        title="Synthetic US airport network · line width shows allocated capacity",
        height=520, margin={"l": 12, "r": 12, "b": 12, "t": 48},
        legend={"orientation": "h", "y": 0.01, "x": 0.02},
        geo={
            "scope": "usa", "projection": {"type": "albers usa"},
            "showland": True, "landcolor": "#f1f5f9",
            "showlakes": True, "lakecolor": "#dbeafe",
            "showcoastlines": True, "coastlinecolor": "#94a3b8",
            "showsubunits": True, "subunitcolor": "#cbd5e1",
            "showocean": True, "oceancolor": "#eff6ff",
        },
        paper_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def capacity_plot(rows):
    fig=go.Figure()
    fig.add_bar(x=[r["flight"] for r in rows],y=[r["available"] for r in rows],name="Available",marker_color="#dbeafe")
    fig.add_bar(x=[r["flight"] for r in rows],y=[r["used"] for r in rows],name="Allocated",marker_color="#0f766e")
    fig.update_layout(barmode="overlay",height=370,margin={"t":25,"l":40,"r":20,"b":100},yaxis_title="Seats",
                      legend={"orientation":"h","y":1.12})
    return fig
