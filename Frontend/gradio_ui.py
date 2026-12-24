import gradio as gr
from pathlib import Path
from Helpers.data_loader import load_inputs
from Frontend.callbacks import run_routing,ROUTE_COLUMNS
from Frontend.visualizations import network_plot
from Frontend.workflow_view import create_workflow_view
from Frontend.settings import allowed_providers
from Prompts import load_prompt
from Backend.model_store import model_inventory

def create_ui():
    airports,flights,demand=load_inputs()
    css=Path(__file__).with_name("styles.css").read_text(encoding="utf-8")
    theme=gr.themes.Soft(primary_hue="teal",secondary_hue="blue")
    with gr.Blocks(title="Agentic_Routing",theme=theme,css=css,analytics_enabled=False) as demo:
        gr.Markdown("# Agentic_Routing\nMulti-source passenger routing · Synthetic airline network",elem_id="app-title")
        with gr.Row():
            run=gr.Button("Optimize routing",variant="primary",scale=2)
            reset=gr.Button("Reset input tables",scale=1)
        report=gr.Markdown("Set objectives and run the optimizer. All flight records are synthetic.")
        with gr.Tabs():
            with gr.Tab("Dashboard"):
                metrics=gr.Markdown("### 8 airports · 800 baseline passengers · 12 flight connections")
                request=gr.Textbox(label="Routing request / planning note",value=load_prompt("default_request"),lines=2,max_lines=5)
                gr.Markdown("Numeric controls on the Inputs and Simulation tabs are authoritative; the optional LLM summarizes the request.")
                graph=gr.Plot(value=network_plot(airports,flights.to_dict("records")),label="Routing network")
            with gr.Tab("Inputs"):
                gr.Markdown("### Passenger demand")
                demand_input=gr.Dataframe(value=demand,datatype=["str","str","number"],interactive=True,
                       row_count=(len(demand),"dynamic"),col_count=(3,"fixed"),type="pandas")
                gr.Markdown("### Flight connections")
                flight_input=gr.Dataframe(value=flights,datatype=["str","str","number","number","number","number"],
                    interactive=True,row_count=(len(flights),"dynamic"),col_count=(6,"fixed"),type="pandas")
                with gr.Row():
                    cost=gr.Slider(0,100,value=50,label="Cost weight")
                    time=gr.Slider(0,100,value=30,label="Time weight")
                    risk=gr.Slider(0,100,value=20,label="Delay risk weight")
                with gr.Row():
                    spare=gr.Slider(0,50,value=0,step=1,label="Reserve seats (%)")
                    max_stops=gr.Slider(0,3,value=1,step=1,label="Maximum stops")
                    max_hours=gr.Slider(1,24,value=12,step=.5,label="Maximum journey hours")
                    connection=gr.Slider(0,4,value=1,step=.25,label="Connection allowance (h)")
            with gr.Tab("Agents"):
                gr.Markdown("### Supervisor · Network · Demand · Risk · Cost · Routing · Optimization · Validation · Disruption")
                plan=gr.Textbox(label="Supervisor interpretation",interactive=False,lines=3)
                log=gr.Textbox(label="Execution log",interactive=False,lines=12)
            with gr.Tab("Workflow"):
                create_workflow_view()
            with gr.Tab("Results"):
                routes=gr.Dataframe(headers=ROUTE_COLUMNS,interactive=False)
                caps=gr.Plot(label="Flight capacity utilization")
                validation=gr.JSON(label="Independent validation and metrics")
                with gr.Row():
                    csv_export=gr.File(label="Route allocations (CSV)",interactive=False)
                    json_export=gr.File(label="Routing report (JSON)",interactive=False)
                    plots_export=gr.File(label="All interactive plots (ZIP)",interactive=False)
                    log_export=gr.File(label="Execution log (TXT)",interactive=False)
            with gr.Tab("Simulation"):
                gr.Markdown("### Disruption scenario\nThese controls update the network before the next optimization.")
                closed=gr.Dropdown(["None"]+airports.airport.tolist(),value="None",label="Airport closure")
                cap_factor=gr.Slider(0,100,value=100,step=5,label="Remaining capacity (%)")
                demand_factor=gr.Slider(0,3,value=1,step=.05,label="Demand multiplier")
                partial=gr.Checkbox(value=False,label="If full service is infeasible, explicitly authorize partial-service recovery")
                gr.Markdown("### Synthetic predictive models")
                predictions=gr.Checkbox(value=False,label="Use synthetic demand, risk and cost predictions (replaces table estimates)")
                weekend=gr.Checkbox(value=False,label="Weekend demand forecast")
                with gr.Row():
                    weather=gr.Slider(0,1,value=.3,step=.05,label="Weather severity")
                    congestion=gr.Slider(0,1,value=.3,step=.05,label="Congestion")
                    fuel=gr.Slider(.8,1.3,value=1,step=.05,label="Fuel price index")
            with gr.Tab("Settings"):
                provider=gr.Dropdown(allowed_providers(),value="none",label="Supervisor LLM provider")
                gr.Markdown("### Deployed model performance")
                gr.Dataframe(
                    headers=["Model","Algorithm","Release","Train rows","Test rows","Held-out metrics","Artifact status"],
                    value=model_inventory(), interactive=False, label="Synthetic model release"
                )
                gr.Markdown("Artifacts are trained offline and loaded for inference. Restart the app after deploying an approved model release.")

                gr.Markdown("**Orchestration:** LangGraph · **Routing:** NetworkX · **Solver:** OR-Tools CP-SAT\n\n"
                    "Default mode requires no API key. Optional cloud providers are enabled by server environment variables. "
                    "Synthetic models are demonstrations only. Fixed flight-leg graph and fixed connection allowance; not an operational schedule.")
        inputs=[request,demand_input,flight_input,cost,time,risk,spare,max_stops,max_hours,connection,
                closed,cap_factor,demand_factor,partial,predictions,weekend,weather,congestion,fuel,provider]
        outputs=[report,metrics,plan,log,routes,graph,caps,validation,csv_export,json_export,plots_export,log_export]
        run.click(run_routing,inputs=inputs,outputs=outputs,concurrency_limit=2,api_name="optimize")
        reset.click(lambda:(demand.copy(),flights.copy()),outputs=[demand_input,flight_input],queue=False)
    return demo
