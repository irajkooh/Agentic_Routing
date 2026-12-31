import gradio as gr
import json
import pandas as pd
from pathlib import Path
from Helpers.data_loader import load_inputs
from Frontend.callbacks import (
    apply_scenario_json,
    begin_optimization,
    automatic_prediction_mode,
    automatic_prediction_toggle,
    balance_cost_weight,
    balance_risk_weight,
    balance_time_weight,
    prepare_prediction_models,
    convert_request_to_scenario_json,
    invalidate_scenario_conversion,
    load_selected_scenario_preset,
    require_scenario_apply,
    save_dashboard_scenario,
    stop_scenario_conversion,
    run_routing,
    load_run_selection,
    load_selected_run_plot,
    ROUTE_COLUMNS,
)
from Frontend.visualizations import network_plot
from Frontend.workflow_view import create_workflow_view
from Frontend.settings import allowed_providers
from Backend.model_store import model_inventory
from Helpers.scenario_profiles import (
    list_scenario_profiles,
    load_scenario_profile,
    load_default_scenario_profile,
    scenario_control_values,
)
from Frontend.system_chat import (
    FAQS, begin_chat_question, clear_chat_session, finish_chat_display,
    stream_finish_chat_question,
)
from Helpers.run_history import (
    OPTIMIZED_RUNS_ROOT,
    delete_button_state,
    delete_saved_runs,
    list_saved_runs,
    run_management_choices,
    load_run_details,
    refresh_run_choices,
    update_run_delete_mode,
    reset_run_selection,
    delete_scenario_and_runs,
    scenario_delete_button_state,
)

def create_ui():
    airports,flights,demand=load_inputs()
    profile_names=list_scenario_profiles()
    try:
        baseline_profile=load_default_scenario_profile()
    except ValueError:
        baseline_profile=load_scenario_profile(profile_names[0]) if profile_names else None
    if baseline_profile is None:
        raise ValueError("Could not load the built-in synthetic baseline scenario.")
    baseline=baseline_profile["scenario"]
    demand=pd.DataFrame(baseline_profile["input_data"]["demand"],columns=["origin","destination","passengers"])
    flights=pd.DataFrame(baseline_profile["input_data"]["flights"],columns=["origin","destination","capacity","cost","hours","risk"])
    run_ids=list_saved_runs()
    run_choices=run_management_choices(run_ids)
    selected_run=None
    initial_run=load_run_details(selected_run)
    css=Path(__file__).with_name("styles.css").read_text(encoding="utf-8")
    theme=gr.themes.Soft(primary_hue="teal",secondary_hue="blue")
    with gr.Blocks(title="Agentic_Routing",theme=theme,css=css,analytics_enabled=False) as demo:
        gr.Markdown("# Agentic_Routing\nMulti-source passenger routing · Synthetic airline network",elem_id="app-title")
        with gr.Row():
            run=gr.Button("Optimize routing",variant="primary",scale=2,interactive=False,
                          elem_id="optimize-routing")
            reset=gr.Button("Reset input tables",scale=1)
        run_readiness=gr.Markdown("🔒 **Not ready:** convert the planning note, review the JSON, then apply it.")
        prediction_feedback=gr.Markdown(elem_id="prediction-feedback")
        model_preparation_feedback=gr.HTML(value="",elem_id="model-preparation-feedback")
        model_preparation_state=gr.State({})
        workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
        report=gr.Markdown("Set objectives and run the optimizer. All flight records are synthetic.")
        conversion_ready=gr.State(False)
        with gr.Tabs(elem_id="main-tabs"):
            with gr.Tab("Workflow"):
                workflow_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                create_workflow_view()
            with gr.Tab("Optimize"):
                optimize_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                metrics=gr.Markdown("### 8 airports · 800 baseline passengers · 12 flight connections")
                profile=gr.Dropdown(profile_names,value=None,allow_custom_value=True,
                    label="Synthetic scenario preset (edit JSON in Scenarios/ before launching)",elem_id="scenario-profile")
                with gr.Row():
                    confirm_delete_scenario=gr.Checkbox(
                        label="Delete this preset and all runs created from it",value=False,scale=3
                    )
                    delete_scenario_button=gr.Button(
                        "Delete selected scenario",variant="stop",interactive=False,scale=2
                    )
                scenario_delete_status=gr.Markdown()
                with gr.Row():
                    new_scenario_name=gr.Textbox(label="New scenario name",value="scenario_1",
                                                 placeholder="Winter disruption scenario",scale=3)
                    save_scenario=gr.Button("Save current scenario as preset",scale=2,
                                            interactive=True,elem_id="save-scenario-button")
                scenario_save_status=gr.Markdown(
                    "Save the current settings and Inputs tables at any time. Optimization still requires "
                    "converting the planning note, reviewing the JSON, and clicking **Apply JSON to controls**. "
                    "Enter a readable name, such as `Winter storm in Atlanta`. The filename starts with that name, then the run-style date/time and UTC offset plus a short suffix."
                )
                request=gr.Textbox(label="Routing request / planning note",value=baseline.request,lines=2,max_lines=5)
                provider=gr.Dropdown(allowed_providers(),value=None,
                    label="LLM provider for scenario conversion and Chat",elem_id="llm-provider")
                with gr.Row():
                    convert_scenario=gr.Button("Convert text to scenario JSON")
                    stop_conversion=gr.Button("Stop conversion",variant="stop",elem_id="stop-scenario-conversion")
                    apply_scenario=gr.Button("Apply JSON to controls",interactive=False)
                conversion_status=gr.Markdown("Conversion status appears here.")
                scenario_json=gr.Textbox(label="Scenario JSON (editable before applying)",lines=14,
                                         interactive=True,elem_id="scenario-json-editor",
                                         placeholder="Convert scenario text or paste a validated Scenario JSON object here.")
                scenario_apply_status=gr.Markdown()
                gr.Markdown("Edit preset JSON files in `Scenarios/` before launching, or write a planning note, select Ollama or OpenAI above, and convert it to JSON. Review the JSON, then Apply to load its routing values into the controls. See `Scenarios/README.md` for field meanings and examples.")
                with gr.Accordion("Scenario field guide",open=False):
                    gr.Markdown("""
                    - **Weights [cost, time, risk]** are relative priorities (for example, `[50, 30, 20]`); they are normalized automatically.
                    - **Demand factor** multiplies passenger counts: `1.20` is 20% more demand; `0.90` is 10% less.
                    - **Capacity factor** is the fraction of original seats left available. **Reserve seats** are held back after that factor: usable seats = capacity × factor × (1 − reserve).
                    - **Maximum stops** counts intermediate airports (`0` means direct only); **maximum journey hours** is the route limit; **connection allowance** is added per transfer.
                    - **Close airport** removes every flight to and from that airport. **Allow partial service** authorizes serving fewer passengers only if full service is infeasible.
                    - **Prediction mode** turns on automatically when weekend, weather, congestion, or fuel settings differ from the neutral defaults. It replaces table estimates for demand, cost, and risk.
                    - **Solver time limit** is measured in seconds. A time-limited feasible solution may not be proven optimal.

                    The field-by-field ranges and examples are in `Scenarios/README.md`.
                    """)
                graph=gr.Plot(value=network_plot(airports,flights.to_dict("records")),label="Routing network")
            with gr.Tab("Results"):
                results_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                gr.Markdown("### Optimizer vs baseline\nThe baseline assigns shortest-hop routes in demand row order while sharing flight capacity. Positive chart values mean the optimizer improved that KPI.")
                comparison_plot=gr.Plot(label="Optimizer vs shortest-hop-first baseline")
                comparison_table=gr.Dataframe(
                    headers=["Metric","Baseline","Optimized","Change"],
                    value=pd.DataFrame(columns=["Metric","Baseline","Optimized","Change"]),
                    interactive=False,label="Exact comparison metrics",
                )
                model_performance_plot=gr.Plot(label="Held-out model performance")
                model_performance_status=gr.Markdown()
                routes=gr.Dataframe(headers=ROUTE_COLUMNS,interactive=False)
                caps=gr.Plot(label="Flight capacity utilization")
                validation=gr.Code(language="json",lines=22,show_line_numbers=True,interactive=False,
                                   label="Independent validation and metrics")
                with gr.Row():
                    csv_export=gr.File(label="Route allocations (CSV)",interactive=False)
                    json_export=gr.File(label="Routing report (JSON)",interactive=False)
                    plots_export=gr.File(label="All interactive plots (ZIP)",interactive=False)
                    log_export=gr.File(label="Execution log (TXT)",interactive=False)
                    scenario_export=gr.File(label="Scenario used (JSON)",interactive=False)
            with gr.Tab("Chat"):
                chat_workspace_context=gr.Markdown("### Project knowledge chat\nIndependent of the selected optimization run. Chat searches the full set of PDFs in `Docs/` and project data files, then cites retrieved sources.")
                gr.Markdown("Ask about the Agentic_Routing pilot. Answers use the current files in `Data/` and every PDF in `Docs/`, cite their sources, and say when the knowledge base does not contain the answer. Chat remembers recent messages for follow-up questions; use **Clear conversation** to reset that memory. Repeated questions can return from a short-lived answer cache. If one LLM provider is configured, Chat uses it automatically. If multiple providers are available, select one in the Optimize tab.")
                chatbot=gr.Chatbot(type="messages",height=420,
                    value=[{"role":"assistant","content":"Hi! Ask me about the agents, scenarios, optimization, predictions, or saved results."}],
                    elem_id="system-help-chat",allow_tags=False)
                chat_pending=gr.State(None)
                chat_memory=gr.State(
                    [{"role":"assistant","content":"Hi! Ask me about the agents, scenarios, optimization, predictions, or saved results."}])
                with gr.Row():
                    chat_input=gr.Textbox(label="Ask a system question",placeholder="Type a question about this pilot…",scale=5,
                                          elem_id="chat-question-input")
                    chat_send=gr.Button("Ask",variant="primary",scale=1)
                    with gr.Column(scale=2):
                        clear_chat=gr.Button("Clear conversation")
                        copy_chat=gr.Button("Copy conversation",elem_id="copy-conversation-button")
                copy_chat_status=gr.Markdown()
                gr.Markdown("### Common questions")
                faq_buttons=[]
                with gr.Row():
                    with gr.Column():
                        for index,faq in enumerate(FAQS[:5],start=1):
                            faq_buttons.append(gr.Button(faq["question"],elem_id=f"system-faq-{index}"))
                    with gr.Column():
                        for index,faq in enumerate(FAQS[5:],start=6):
                            faq_buttons.append(gr.Button(faq["question"],elem_id=f"system-faq-{index}"))
            with gr.Tab("Inputs"):
                inputs_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                gr.Markdown("### Passenger demand")
                demand_input=gr.Dataframe(value=demand,datatype=["str","str","number"],interactive=True,
                       row_count=(len(demand),"dynamic"),col_count=(3,"fixed"),type="pandas")
                gr.Markdown("### Flight connections")
                flight_input=gr.Dataframe(value=flights,datatype=["str","str","number","number","number","number"],
                    interactive=True,row_count=(len(flights),"dynamic"),col_count=(6,"fixed"),type="pandas")
                with gr.Row():
                    cost=gr.Slider(0,100,value=baseline.weights[0],step=1,label="Cost weight (%)")
                    time=gr.Slider(0,100,value=baseline.weights[1],step=1,label="Journey time weight (%)")
                    risk=gr.Slider(0,100,value=baseline.weights[2],step=1,label="Delay risk weight (%)")
                with gr.Row():
                    spare=gr.Slider(0,50,value=baseline.spare_capacity*100,step=1,label="Reserve seats (%)")
                    max_stops=gr.Slider(0,3,value=baseline.max_stops,step=1,label="Maximum stops")
                    max_hours=gr.Slider(1,24,value=baseline.max_hours,step=.5,label="Maximum journey hours")
                    connection=gr.Slider(0,4,value=baseline.connection_hours,step=.25,label="Connection allowance (h)")
            with gr.Tab("Agents"):
                agents_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                gr.Markdown("### Supervisor · Trainer · Network · Demand · Risk · Cost · Routing · Optimization · Validation · Disruption")
                plan=gr.Textbox(label="Supervisor interpretation",interactive=False,lines=3)
                log=gr.Textbox(label="Execution log",interactive=False,lines=12)
            with gr.Tab("Runs") as runs_tab:
                runs_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                gr.Markdown("Browse timestamped optimization folders and inspect the reports, inputs, logs, and plots saved directly under `Optimized_Runs/`.")
                with gr.Row():
                    run_select=gr.Dropdown(choices=run_choices,value=None,multiselect=False,
                                           label="Saved runs (select one to view; select multiple or All saved runs to delete)",scale=4,
                                           elem_id="saved-run-selector")
                    refresh_runs=gr.Button("Refresh runs",scale=1)
                with gr.Row():
                    confirm_delete_runs=gr.Checkbox(label="I understand this deletes the selected runs or all saved runs, and any unused user-created preset tied to them",value=False,scale=3)
                    delete_runs_button=gr.Button("Delete selected runs",variant="stop",interactive=False,scale=2)
                delete_status=gr.Markdown()
                run_summary=gr.Markdown(value=initial_run[0])
                with gr.Accordion("Saved run files (same contents as Optimized_Runs)",open=False):
                    run_files=gr.File(value=initial_run[5],label="Run files and plot files",file_count="multiple",interactive=False)
                with gr.Tabs():
                    with gr.Tab("Solution"):
                        run_routes=gr.Dataframe(value=initial_run[1],headers=ROUTE_COLUMNS,interactive=False,label="Route allocations")
                    with gr.Tab("Routing report"):
                        gr.Markdown("**Full run report** · Solver plan, route allocations, validation checks, and run metadata.")
                        run_report=gr.Code(value=initial_run[2] if selected_run else "",
                                           language="json",lines=28,show_line_numbers=True,interactive=False,
                                           label="Routing report",elem_id="run-report-view")
                    with gr.Tab("Scenario and inputs"):
                        gr.Markdown("**Exact inputs used for this run** · Scenario settings, flight rows, and passenger demand rows.")
                        run_scenario=gr.Code(value=initial_run[3] if selected_run else "",
                                             language="json",lines=28,show_line_numbers=True,interactive=False,
                                             label="Scenario and input snapshot",elem_id="run-scenario-view")
                    with gr.Tab("Execution log"):
                        gr.Markdown("**Run event trace** · Read-only log saved with this optimization.")
                        run_log=gr.Code(value=initial_run[4],language="shell",lines=14,show_line_numbers=True,
                                        interactive=False,label="Execution log",elem_id="run-log-view")
                    with gr.Tab("Plots"):
                        gr.Markdown("Select an HTML or SVG plot to open it in a new browser tab.")
                        with gr.Row():
                            run_plot_select=gr.Dropdown(choices=initial_run[6]["choices"],value=None,label="Select plot",scale=4,
                                                        elem_id="saved-plot-selector")
                            run_plot_file=gr.File(value=initial_run[7],label="Open or download selected plot",interactive=False,scale=2)
            with gr.Tab("Simulation"):
                simulation_workspace_context=gr.Markdown("### Scenario workspace\nBaseline inputs are loaded. No preset or saved run is selected.")
                gr.Markdown("### Disruption scenario\nThese controls update the network before the next optimization.")
                closed=gr.Dropdown(["None"]+airports.airport.tolist(),value=None,label="Airport closure")
                cap_factor=gr.Slider(0,100,value=baseline.capacity_factor*100,step=5,label="Remaining capacity (%)")
                demand_factor=gr.Slider(0,3,value=baseline.demand_factor,step=.05,label="Demand multiplier")
                partial=gr.Checkbox(value=baseline.allow_partial,label="If full service is infeasible, explicitly authorize partial-service recovery")
                gr.Markdown("### Synthetic predictive models")
                predictions=gr.Checkbox(value=baseline.use_predictions,label="Use synthetic demand, risk and cost predictions (automatic)",interactive=False)
                prediction_mode_status=gr.Markdown()
                weekend=gr.Checkbox(value=baseline.weekend,label="Weekend demand forecast")
                with gr.Row():
                    weather=gr.Slider(0,1,value=baseline.weather,step=.05,label="Weather severity")
                    congestion=gr.Slider(0,1,value=baseline.congestion,step=.05,label="Congestion")
                    fuel=gr.Slider(.8,1.3,value=baseline.fuel_index,step=.05,label="Fuel price index")
                    time_limit=gr.Slider(1,60,value=baseline.time_limit,step=1,label="Solver time limit (s)")
            with gr.Tab("Settings"):
                gr.Markdown("### Deployed model performance")
                settings_context=gr.Markdown("No saved run is selected. Model preparation runs only when prediction is ON.")
                model_table=gr.Dataframe(
                    headers=["Model","Algorithm","Release","Train rows","Test rows","Held-out metrics","Artifact status"],
                    value=model_inventory(), interactive=False, label="Synthetic model release"
                )
                refresh_models=gr.Button("Refresh model status")
                gr.Markdown("When prediction is ON, the Trainer verifies and loads approved model releases. Model training runs offline with `python -m Helpers.train_models`; a routing request never trains or promotes a model. If a required artifact is missing or invalid, the prediction run stops with an error. When prediction is OFF, it skips model checks and does not create `Trained-models/`.")

                gr.Markdown("**Orchestration:** LangGraph · **Routing:** NetworkX · **Solver:** OR-Tools CP-SAT\n\n"
                    "Default mode requires no API key. Optional cloud providers are enabled by server environment variables. "
                    "Synthetic models are demonstrations only. Fixed flight-leg graph and fixed connection allowance; not an operational schedule.")
        inputs=[request,demand_input,flight_input,cost,time,risk,spare,max_stops,max_hours,connection,
                closed,cap_factor,demand_factor,partial,predictions,weekend,weather,congestion,fuel,time_limit,provider,profile,conversion_ready,
                model_preparation_state]
        outputs=[report,metrics,plan,log,routes,graph,caps,validation,comparison_plot,comparison_table,
                 model_performance_plot,model_performance_status,
                 csv_export,json_export,plots_export,log_export,scenario_export,
                 run_select]
        profile_controls=[request,cost,time,risk,spare,max_stops,max_hours,connection,closed,cap_factor,
                          demand_factor,partial,predictions,weekend,weather,congestion,fuel,time_limit]
        workspace_outputs=[workspace_context,workflow_workspace_context,optimize_workspace_context,
                           results_workspace_context,inputs_workspace_context,agents_workspace_context,runs_workspace_context,
                           simulation_workspace_context,report,metrics,plan,log,routes,graph,caps,validation,
                           comparison_plot,comparison_table,model_performance_plot,model_performance_status,
                           csv_export,json_export,plots_export,log_export,scenario_export,profile,
                           *profile_controls,demand_input,flight_input,scenario_json,conversion_ready,
                           conversion_status,run_readiness,scenario_apply_status,run,save_scenario,
                           apply_scenario,prediction_mode_status,prediction_feedback,run_summary,
                           run_routes,run_report,run_scenario,run_log,run_files,run_plot_select,
                           run_plot_file,settings_context]
        conversion_event=convert_scenario.click(convert_request_to_scenario_json,
            inputs=[request,cost,time,risk,spare,max_stops,max_hours,connection,closed,cap_factor,
                    demand_factor,partial,predictions,weekend,weather,congestion,fuel,time_limit,provider,flight_input],
            outputs=[scenario_json,conversion_ready,conversion_status,run,run_readiness,apply_scenario])
        profile.select(load_selected_scenario_preset,inputs=[profile,confirm_delete_runs],
                       outputs=[*profile_controls,demand_input,flight_input,scenario_apply_status,run,save_scenario,
                                conversion_ready,run_readiness,prediction_mode_status,prediction_feedback,apply_scenario,
                                scenario_json,conversion_status,graph,run_select,profile],queue=False,cancels=[conversion_event]).then(
            load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False)
        profile.change(scenario_delete_button_state,inputs=[profile,confirm_delete_scenario],
                       outputs=delete_scenario_button,queue=False)
        confirm_delete_scenario.change(scenario_delete_button_state,
            inputs=[profile,confirm_delete_scenario],outputs=delete_scenario_button,queue=False)
        delete_scenario_button.click(delete_scenario_and_runs,
            inputs=[profile,confirm_delete_scenario],
            outputs=[profile,confirm_delete_scenario,delete_scenario_button,scenario_delete_status,
                     new_scenario_name],
            queue=False).then(reset_run_selection,inputs=run_select,
                outputs=[run_select,confirm_delete_runs,delete_runs_button],queue=False).then(
                load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False)
        save_scenario.click(save_dashboard_scenario,
            inputs=[new_scenario_name,request,cost,time,risk,spare,max_stops,max_hours,connection,
                    closed,cap_factor,demand_factor,partial,predictions,weekend,weather,congestion,
                    fuel,time_limit,provider,demand_input,flight_input,conversion_ready],
            outputs=[profile,scenario_save_status,run,save_scenario,new_scenario_name,scenario_json,
                     conversion_ready,conversion_status,scenario_apply_status,run_readiness,apply_scenario],
            queue=False,cancels=[conversion_event])
        stop_conversion.click(stop_scenario_conversion,
            outputs=[scenario_json,conversion_ready,conversion_status,run,run_readiness,apply_scenario],
            cancels=[conversion_event],queue=False)
        apply_scenario.click(apply_scenario_json,inputs=[scenario_json,demand_input,flight_input,conversion_ready],
            outputs=[*profile_controls,demand_input,flight_input,scenario_apply_status,run,save_scenario,conversion_ready,run_readiness,prediction_mode_status,prediction_feedback,apply_scenario],queue=False)
        for prediction_input in (weekend,weather,congestion,fuel):
            prediction_input.change(automatic_prediction_toggle,
                inputs=[weekend,weather,congestion,fuel],
                outputs=[predictions],queue=False)
        for weight_control, balance_fn in ((cost,balance_cost_weight),(time,balance_time_weight),(risk,balance_risk_weight)):
            weight_control.input(balance_fn,inputs=[cost,time,risk],outputs=[cost,time,risk],queue=False)
        request.input(invalidate_scenario_conversion,
            outputs=[run,save_scenario,scenario_apply_status,run_readiness,apply_scenario,conversion_ready,
                     scenario_json,conversion_status],queue=False,cancels=[conversion_event])
        scenario_json.change(require_scenario_apply,inputs=conversion_ready,
            outputs=[run,save_scenario,scenario_apply_status,run_readiness,apply_scenario],
            queue=False,cancels=[conversion_event])
        run_select.change(load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False)
        plot_root_js=json.dumps(str(OPTIMIZED_RUNS_ROOT.resolve()))
        open_plot_js=f"""(runIds, plotName) => {{
            const plotRoot = {plot_root_js};
            const runId = Array.isArray(runIds)
                ? (runIds.length === 1 ? runIds[0] : null)
                : runIds;
            if (runId && plotName && /\\.(html|svg)$/i.test(plotName)) {{
                const filePath = `${{plotRoot}}/${{runId}}/plots/${{plotName}}`;
                window.open(`${{window.location.origin}}/gradio_api/file=${{encodeURI(filePath)}}`, "_blank");
            }}
            return [runIds, plotName];
        }}"""
        run_plot_select.input(
            load_selected_run_plot,
            inputs=[run_select,run_plot_select],
            outputs=run_plot_file,
            queue=False,
            js=open_plot_js,
        )
        refresh_runs.click(refresh_run_choices,inputs=[run_select,confirm_delete_runs],
            outputs=run_select,queue=False).then(
            load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False)
        runs_tab.select(reset_run_selection,inputs=run_select,
            outputs=[run_select,confirm_delete_runs,delete_runs_button],queue=False).then(
            load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False)
        run_select.change(delete_button_state,inputs=[run_select,confirm_delete_runs],
            outputs=delete_runs_button,queue=False)
        confirm_delete_runs.change(update_run_delete_mode,inputs=[confirm_delete_runs,run_select],
            outputs=[run_select,delete_runs_button],queue=False)
        delete_runs_button.click(delete_saved_runs,
            inputs=[run_select,confirm_delete_runs],
            outputs=[run_select,delete_runs_button,delete_status,
                     profile,
                     run_summary,run_routes,run_report,run_scenario,run_log,run_files,run_plot_select,run_plot_file],
            queue=False).then(load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False)
        chat_submit_outputs=[chat_input,chatbot,chat_pending,chat_memory,chat_send]
        chat_stream_outputs=[chatbot,chat_pending,chat_memory,chat_input]
        chat_thinking_js="""(question, history) => {
            if (String(question || "").trim()) {
                const field = document.querySelector("#chat-question-input textarea, #chat-question-input input");
                if (field) {
                    field.setAttribute("aria-busy", "true");
                    field.value = "Thinking...";
                }
            }
            return [question, history];
        }"""
        chat_finished_js="""() => {
            const field = document.querySelector("#chat-question-input textarea, #chat-question-input input");
            field?.removeAttribute("aria-busy");
            return [];
        }"""
        # Gradio's default progress overlay covers the question field while
        # waiting for the first token. The field itself provides that feedback.
        chat_triggers = [(chat_input.submit, chat_input), (chat_send.click, chat_input)]
        chat_triggers.extend((button.click, button) for button in faq_buttons)
        for trigger, question_source in chat_triggers:
            trigger(
                begin_chat_question, inputs=[question_source, chat_memory], outputs=chat_submit_outputs,
                queue=False, js=chat_thinking_js, show_progress="hidden",
            ).then(
                stream_finish_chat_question, inputs=[chat_pending, provider], outputs=chat_stream_outputs,
                queue=True, show_progress="hidden",
            ).then(
                finish_chat_display, outputs=[chat_input, chat_send], queue=False,
                js=chat_finished_js, show_progress="hidden",
            )
        clear_chat.click(clear_chat_session,outputs=[chatbot,chat_memory],queue=False)
        copy_chat_js="""async (messages) => {
            const contentText = (content) => {
                if (typeof content === "string") return content;
                if (Array.isArray(content)) {
                    return content.map((part) => {
                        if (typeof part === "string") return part;
                        if (part && typeof part.text === "string") return part.text;
                        if (part && typeof part.alt_text === "string") return part.alt_text;
                        return "";
                    }).join("");
                }
                return "";
            };
            const transcript = (messages || []).map((message) => {
                const role = message.role === "assistant" ? "Assistant" : "You";
                return `${role}: ${contentText(message.content)}`;
            }).join("\\n\\n");
            try {
                if (navigator.clipboard && window.isSecureContext) {
                    await navigator.clipboard.writeText(transcript);
                } else {
                    const area = document.createElement("textarea");
                    area.value = transcript;
                    area.style.position = "fixed";
                    area.style.opacity = "0";
                    document.body.appendChild(area);
                    area.focus();
                    area.select();
                    const copied = document.execCommand("copy");
                    area.remove();
                    if (!copied) throw new Error("Clipboard access was blocked");
                }
                return `Copied ${messages?.length || 0} messages.`;
            } catch (error) {
                return "Could not copy the conversation. Check the browser clipboard permission and try again.";
            }
        }"""
        copy_chat.click(None,inputs=chatbot,outputs=copy_chat_status,js=copy_chat_js,queue=False)
        disable_optimize_js="""(...values) => {
            const root = document.getElementById("optimize-routing");
            const button = root?.matches("button") ? root : root?.querySelector("button");
            if (button) {
                button.disabled = true;
                button.setAttribute("aria-disabled", "true");
            }
            return values;
        }"""
        run.click(begin_optimization,
            inputs=[weekend,weather,congestion,fuel],
            outputs=[predictions,prediction_mode_status,prediction_feedback,run,model_preparation_feedback,
                     model_preparation_state],
            queue=False,js=disable_optimize_js
        ).then(prepare_prediction_models,inputs=[predictions],
               outputs=[model_preparation_feedback,model_preparation_state],queue=True
        ).then(run_routing,inputs=inputs,outputs=outputs,concurrency_limit=2,api_name=False).then(
            load_run_selection,inputs=[run_select,profile],outputs=workspace_outputs,queue=False
        ).then(model_inventory,outputs=model_table,queue=False)
        refresh_models.click(model_inventory,outputs=model_table,queue=False)
        reset.click(lambda:(demand.copy(),flights.copy()),outputs=[demand_input,flight_input],queue=False)
    return demo
