"""Deterministic, capacity-aware baseline for comparing routing allocations."""


def shortest_hop_first(routes, demand, flights):
    """Allocate each OD to its fewest-leg routes in demand order.

    This intentionally simple policy is a reproducible benchmark, not a second
    optimizer. It shares flight capacity across ODs and may leave demand
    unserved when earlier ODs consume a constrained leg.
    """
    remaining_capacity = {
        (flight["origin"], flight["destination"]): int(flight.get("available", 0))
        for flight in flights
    }
    by_od = {}
    for route in routes:
        by_od.setdefault((route["origin"], route["destination"]), []).append(route)
    allocations = []
    for request in demand:
        od = (request["origin"], request["destination"])
        remaining_demand = int(request["passengers"])
        candidates = sorted(
            by_od.get(od, []),
            key=lambda route: (len(route["legs"]), route.get("route_id", 0)),
        )
        for route in candidates:
            if remaining_demand <= 0:
                break
            available = min(
                (remaining_capacity.get(tuple(leg), 0) for leg in route["legs"]),
                default=0,
            )
            passengers = min(remaining_demand, available)
            if passengers <= 0:
                continue
            allocations.append({**route, "passengers": passengers})
            remaining_demand -= passengers
            for leg in route["legs"]:
                remaining_capacity[tuple(leg)] -= passengers
    return allocations


def allocation_metrics(allocations, demand):
    requested = sum(int(row["passengers"]) for row in demand)
    served = sum(int(row["passengers"]) for row in allocations)
    total_cost = sum(row["passengers"] * row["cost"] for row in allocations)
    total_hours = sum(row["passengers"] * row["hours"] for row in allocations)
    expected_delayed_legs = sum(row["passengers"] * row["risk"] for row in allocations)
    objective = sum(row["passengers"] * round(row["score"] * 100000) for row in allocations) / 100000
    return {
        "served": served,
        "demand": requested,
        "service_rate_pct": 100 * served / requested if requested else 0,
        "total_cost": round(total_cost, 2),
        "mean_hours": round(total_hours / served, 2) if served else 0,
        "expected_delayed_legs": round(expected_delayed_legs, 2),
        "weighted_objective": round(objective, 5),
    }


def compare_allocations(optimized, baseline, demand):
    return {
        "baseline_policy": "Shortest-hop-first, in demand row order, with shared flight capacities",
        "baseline": allocation_metrics(baseline, demand),
        "optimized": allocation_metrics(optimized, demand),
    }
