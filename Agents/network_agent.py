from Backend.network_engine import available_flights, make_graph

def network_agent(state):
    flights=available_flights(state["raw_flights"],state["scenario"])
    network=make_graph(state["airports"],flights)
    return {"flights":flights,"network":network,
            "execution_log":[f"Network: {network.number_of_nodes()} airports, {network.number_of_edges()} available edges."]}
