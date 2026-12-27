from langgraph.graph import StateGraph, START, END
from Agents.shared_state import RoutingState
from Agents.supervisor_agent import supervisor
from Agents.network_agent import network_agent
from Agents.demand_agent import demand_agent
from Agents.risk_agent import risk_agent
from Agents.cost_agent import cost_agent
from Agents.routing_agent import routing_agent
from Agents.optimization_agent import optimization_agent
from Agents.validation_agent import validation_agent
from Agents.disruption_agent import disruption_agent
from Agents.trainer_agent import trainer_agent
from Backend.disruption_engine import recovery_allowed

def next_action(state):
    if state["validation"]["valid"]:
        return "report"
    return "disruption" if recovery_allowed(state) else "failure"

def report(state):
    v=state["validation"]
    sol=state["solution"]
    return {"final_report":(
        f"### Validated {sol['status'].lower()} routing solution\n"
        f"**{v['served']:,} / {v['demand']:,} passengers served** · "
        f"{v['unserved']:,} unserved · **${v['total_cost']:,.2f}** cost · "
        f"{v['mean_hours']:.2f} h average journey.\n\n"
        + ("The solver proved optimality for the rounded weighted objective."
           if sol["optimal"] else "A feasible solution was found; optimality was not proved.")
        + (" Partial-service recovery was explicitly enabled." if sol["partial"] else "")),
        "execution_log":["Report: validated results returned."]}

def failure(state):
    return {"final_report":f"### No validated routing solution\nSolver status: **{state['solution']['status']}**. "
            "No allocation is released. Check inputs, constraints or explicitly enable partial recovery.",
            "execution_log":["Report: no validated solution released."]}

def build_workflow():
    graph=StateGraph(RoutingState)
    nodes={"supervisor":supervisor,"trainer":trainer_agent,"network":network_agent,"demand":demand_agent,
           "risk":risk_agent,"cost":cost_agent,"routing":routing_agent,"optimization":optimization_agent,
           "validation":validation_agent,"disruption":disruption_agent,"report":report,"failure":failure}
    for name,fn in nodes.items():
        graph.add_node(name,fn)
    graph.add_edge(START,"supervisor")
    graph.add_edge("supervisor", "trainer")
    preparation=["network","demand","risk","cost"]
    for node in preparation:
        graph.add_edge("trainer",node)
    graph.add_edge(preparation,"routing")
    graph.add_edge("routing","optimization")
    graph.add_edge("optimization","validation")
    graph.add_conditional_edges("validation",next_action,
        {"report":"report","disruption":"disruption","failure":"failure"})
    graph.add_edge("disruption","routing")
    graph.add_edge("report",END)
    graph.add_edge("failure",END)
    return graph.compile()

workflow=build_workflow()
