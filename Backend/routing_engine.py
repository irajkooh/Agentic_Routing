import networkx as nx


def enumerate_routes(graph, demand, costs, risks, scenario):
    """Enumerate all simple paths within the stop/time limits of the small demo."""
    routes=[]
    wc,wt,wr=scenario.normalized_weights
    for d in demand:
        s,t=d["origin"],d["destination"]
        if not d["passengers"]:
            continue
        for nodes in nx.all_simple_paths(graph,s,t,cutoff=scenario.max_stops+1):
            legs=list(zip(nodes,nodes[1:]))
            cost=sum(costs[e] for e in legs)
            hours=sum(graph.edges[e]["hours"] for e in legs)+scenario.connection_hours*(len(legs)-1)
            risk=sum(risks[e] for e in legs) # expected delayed legs, not a joint probability
            if hours>scenario.max_hours+1e-9:
                continue
            score=wc*cost/500+wt*hours/12+wr*risk/2
            routes.append({"route_id":len(routes),"origin":s,"destination":t,"path":nodes,
                           "cost":cost,"hours":hours,"risk":risk,"score":score,
                           "legs":legs})
    return routes
