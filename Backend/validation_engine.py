"""Validate independently from CP-SAT using original edge inputs."""
from collections import Counter

def validate(solution, demand, flights, costs, risks, scenario):
    errors=[]
    edge_map={(r["origin"],r["destination"]):r for r in flights}
    need={(r["origin"],r["destination"]):r["passengers"] for r in demand}
    od_used,loads=Counter(),Counter()
    total_cost=total_time=total_risk=0.0
    if solution["status"] not in ("OPTIMAL","FEASIBLE"):
        errors.append("Solver returned "+solution["status"])
    for r in solution["allocations"]:
        path=r["path"]
        n=r["passengers"]
        od=(r["origin"],r["destination"])
        if type(n) is not int or n<=0:
            errors.append("Nonpositive or noninteger allocation")
            continue
        if od not in need or not path or (path[0],path[-1])!=od or len(path)!=len(set(path)) or len(path)<2:
            errors.append("Invalid path or endpoints")
            continue
        legs=list(zip(path,path[1:]))
        if len(legs)-1>scenario.max_stops or any(e not in edge_map or edge_map[e]["available"]<=0 for e in legs):
            errors.append("Unavailable leg or stop limit exceeded")
            continue
        hours=sum(edge_map[e]["hours"] for e in legs)+scenario.connection_hours*(len(legs)-1)
        if hours>scenario.max_hours+1e-9:
            errors.append("Travel time limit exceeded")
        od_used[od]+=n
        for e in legs:
            loads[e]+=n
        total_cost+=n*sum(costs[e] for e in legs)
        total_time+=n*hours
        total_risk+=n*sum(risks[e] for e in legs)
    for od,n in need.items():
        if od_used[od]>n or (od_used[od]!=n and not (solution["partial"] and scenario.allow_partial)):
            errors.append(f"Demand violation: {od}")
    for edge,f in edge_map.items():
        if loads[edge]>f["available"]:
            errors.append(f"Capacity violation: {edge}")
    served=sum(od_used.values())
    requested=sum(need.values())
    return {
        "valid":not errors,"errors":errors,"served":served,"demand":requested,
        "unserved":requested-served,"total_cost":round(total_cost,2),
        "mean_hours":round(total_time/served,2) if served else 0,
        "expected_delayed_legs":round(total_risk,2),
        "capacity":[{"flight":f"{a} → {b}","used":loads[a,b],"available":f["available"],
                     "original":f["capacity"]} for (a,b),f in edge_map.items()],
        "unserved_by_od":[{"origin":a,"destination":b,"unserved":n-od_used[a,b]}
                          for (a,b),n in need.items() if n>od_used[a,b]]
    }
