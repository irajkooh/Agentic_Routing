import plotly.graph_objects as go

POSITIONS={"ORD":(0,2),"JFK":(0,1),"BOS":(0,0),"ATL":(1,1.7),"DFW":(1,.3),
           "LAX":(2,2),"SFO":(2,1),"SEA":(2,0)}

def network_plot(airports,flights,loads=None):
    loads=loads or {}
    fig=go.Figure()
    for f in flights:
        a,b=f["origin"],f["destination"]
        if a not in POSITIONS or b not in POSITIONS:
            continue
        x,y=POSITIONS[a]; u,v=POSITIONS[b]
        cap=f.get("available",f["capacity"])
        n=loads.get(f"{a} → {b}",0)
        fig.add_trace(go.Scatter(x=[x,u],y=[y,v],mode="lines",
            line={"width":1+5*n/max(1,cap),"color":"#0f766e" if n else "#cbd5e1","dash":"solid" if cap else "dot"},
            text=[f"{a} → {b}: {n}/{cap} seats"]*2,hoverinfo="text",showlegend=False))
    for role,color in [("source","#2563eb"),("hub","#d97706"),("destination","#0f766e")]:
        subset=airports[airports.role==role]
        fig.add_trace(go.Scatter(x=[POSITIONS[a][0] for a in subset.airport],
             y=[POSITIONS[a][1] for a in subset.airport],text=subset.airport,
             mode="markers+text",textposition="top center",marker={"size":20,"color":color},
             name=role.title(),hovertext=subset.city,hoverinfo="text"))
    fig.update_layout(height=380,margin={"l":20,"r":20,"b":20,"t":20},
        xaxis={"visible":False,"range":[-.25,2.25]},yaxis={"visible":False,"range":[-.4,2.4]},
        legend={"orientation":"h","y":-.04},plot_bgcolor="rgba(0,0,0,0)",paper_bgcolor="rgba(0,0,0,0)")
    return fig


def capacity_plot(rows):
    fig=go.Figure()
    fig.add_bar(x=[r["flight"] for r in rows],y=[r["available"] for r in rows],name="Available",marker_color="#dbeafe")
    fig.add_bar(x=[r["flight"] for r in rows],y=[r["used"] for r in rows],name="Allocated",marker_color="#0f766e")
    fig.update_layout(barmode="overlay",height=370,margin={"t":25,"l":40,"r":20,"b":100},yaxis_title="Seats",
                      legend={"orientation":"h","y":1.12})
    return fig
