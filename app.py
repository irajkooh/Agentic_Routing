import os
from Frontend.gradio_ui import create_ui
from Agents.tools import solve_routing
from Plots_.plot_manager import save_run_plots

demo=create_ui()

if __name__=="__main__":
    plot_dir, _ = save_run_plots(solve_routing(), kind="startup")
    print(f"Baseline plots saved to {plot_dir}", flush=True)
    demo.queue(default_concurrency_limit=2).launch(
        server_name=os.getenv("GRADIO_SERVER_NAME","0.0.0.0" if os.getenv("SPACE_ID") else "127.0.0.1"),
        server_port=int(os.environ["GRADIO_SERVER_PORT"]) if os.getenv("GRADIO_SERVER_PORT") else None,
        share=False, show_error=True, inbrowser=True)
