import pandas as pd
import gradio as gr
from pydantic import ValidationError
from Backend.schemas import Scenario
from Agents.tools import solve_routing
from Helpers.data_loader import load_inputs
from Helpers.export_utils import export_solution
from Frontend.visualizations import network_plot,capacity_plot
from Plots_.plot_manager import save_run_plots

ROUTE_COLUMNS=["Origin","Destination","Path","Passengers","Cost/person","Hours/person","Expected delayed legs/person"]

def run_routing(request,demand,flights,cost,time,risk,spare,max_stops,max_hours,connection,
                closed,cap_factor,demand_factor,partial,predictions,weekend,weather,congestion,fuel,provider):
    try:
        scenario=Scenario(request=request,weights=(cost,time,risk),spare_capacity=spare/100,
            max_stops=int(max_stops),max_hours=max_hours,connection_hours=connection,
            closed_airport=closed,capacity_factor=cap_factor/100,demand_factor=demand_factor,
            allow_partial=partial,use_predictions=predictions,weekend=weekend,weather=weather,
            congestion=congestion,fuel_index=fuel,llm_provider=provider)
        # Server-side authorization of optional paid provider is enforced in UI options and here.
        from Frontend.settings import allowed_providers
        if provider not in allowed_providers():
            raise ValueError("LLM provider is not configured on this server")
        state=solve_routing(scenario,flights.to_dict("records"),demand.to_dict("records"))
        v=state["validation"]
        allocation=state["solution"]["allocations"] if v["valid"] else []
        table=pd.DataFrame([[r["origin"],r["destination"]," → ".join(r["path"]),r["passengers"],
                    round(r["cost"],2),r["hours"],round(r["risk"],4)] for r in allocation],columns=ROUTE_COLUMNS)
        load={r["flight"]:r["used"] for r in v["capacity"]} if v["valid"] else {}
        airports,_,_=load_inputs()
        safe_caps=[{**r,"used":r["used"] if v["valid"] else 0} for r in v["capacity"]]
        csv_path,json_path=export_solution(state if v["valid"] else {**state,"solution":{**state["solution"],"allocations":[]}},table)
        metrics=(f"### {v['served']:,} / {v['demand']:,} served  ·  "
                 f"${v['total_cost']:,.0f} total cost  ·  {v['mean_hours']:.2f} h mean journey"
                 if v["valid"] else "### No validated allocation released")
        plot_dir, plot_zip = save_run_plots(state)
        return (state["final_report"],metrics,state["plan"],"\n".join(state["execution_log"]),
                table,network_plot(airports,state["flights"],load),capacity_plot(safe_caps),v,csv_path,json_path,str(plot_zip))
    except (ValueError,ValidationError,TypeError,KeyError) as exc:
        raise gr.Error(str(exc)[:600]) from exc
