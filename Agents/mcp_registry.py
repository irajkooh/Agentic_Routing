"""Optional MCP stdio server: pip install -r requirements-mcp.txt; python -m Agents.mcp_registry."""
from mcp.server.fastmcp import FastMCP
from Agents.tools import solve_routing,public_result

mcp=FastMCP("Agentic_Routing")

@mcp.tool()
def optimize_synthetic_routing(closed_airport:str="None",allow_partial:bool=False,
                               cost_weight:float=50,time_weight:float=30,risk_weight:float=20):
    """Run the synthetic airline routing optimizer; no real bookings are changed."""
    state=solve_routing({"closed_airport":closed_airport,"allow_partial":allow_partial,
                         "weights":[cost_weight,time_weight,risk_weight]})
    return public_result(state)

if __name__=="__main__":
    mcp.run(transport="stdio")
