"""Integer path allocation with shared edge capacities and optional lexicographic recovery."""
from ortools.sat.python import cp_model

def optimize(routes, demand, flights, scenario, partial=False):
    model=cp_model.CpModel()
    needed={(d["origin"],d["destination"]):d["passengers"] for d in demand}
    x=[model.NewIntVar(0,needed[(r["origin"],r["destination"])],f"x_{i}") for i,r in enumerate(routes)]
    for od,n in needed.items():
        terms=[v for v,r in zip(x,routes) if (r["origin"],r["destination"])==od]
        if partial:
            model.Add(sum(terms)<=n)
        else:
            model.Add(sum(terms)==n)
    for f in flights:
        edge=(f["origin"],f["destination"])
        model.Add(sum(v for v,r in zip(x,routes) if edge in r["legs"])<=f["available"])
    total=sum(x)
    score=sum(v*round(r["score"]*100000) for v,r in zip(x,routes))
    solver=cp_model.CpSolver()
    solver.parameters.max_time_in_seconds=scenario.time_limit
    solver.parameters.num_search_workers=1
    solver.parameters.random_seed=42
    service_optimal=True
    if partial:
        model.Maximize(total)
        status=solver.Solve(model)
        if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
            return {"status":solver.StatusName(status),"allocations":[],"partial":partial,"optimal":False}
        service_optimal=status==cp_model.OPTIMAL
        best=round(solver.ObjectiveValue())
        first=[solver.Value(v) for v in x]
        model.Add(total==best)
    model.Minimize(score)
    status=solver.Solve(model)
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        if not partial:
            return {"status":solver.StatusName(status),"allocations":[],"partial":partial,"optimal":False}
        values=first
        status_name="FEASIBLE"
        optimal=False
    else:
        values=[solver.Value(v) for v in x]
        status_name=solver.StatusName(status)
        optimal=status==cp_model.OPTIMAL and service_optimal
        if not optimal:
            status_name="FEASIBLE"
    allocations=[{**r,"passengers":n} for r,n in zip(routes,values) if n>0]
    return {"status":status_name,"allocations":allocations,"partial":partial,"optimal":optimal}
