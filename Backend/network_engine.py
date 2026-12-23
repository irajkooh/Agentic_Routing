import math
import networkx as nx


def available_flights(flights, scenario):
    """Capacity remaining after disruption and reserve; blocked airports have zero seats."""
    result=[]
    for f in flights:
        row=f.copy()
        cap=math.floor(f["capacity"] * scenario.capacity_factor * (1-scenario.spare_capacity) + 1e-9)
        if scenario.closed_airport in (f["origin"],f["destination"]):
            cap=0
        row["available"]=cap
        result.append(row)
    return result


def make_graph(airports, flights):
    g=nx.DiGraph()
    g.add_nodes_from(airports)
    for f in flights:
        if f["available"]>0:
            g.add_edge(f["origin"],f["destination"],**f)
    return g
