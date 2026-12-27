"""Local Gradio entry point for the Agentic_Routing pilot."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))

from Frontend.gradio_ui import create_ui
from Helpers.run_history import OPTIMIZED_RUNS_ROOT


demo = create_ui()


if __name__ == "__main__":
    demo.queue(default_concurrency_limit=2).launch(
        server_name=os.getenv("GRADIO_SERVER_NAME", "0.0.0.0" if os.getenv("SPACE_ID") else "127.0.0.1"),
        server_port=int(os.environ["GRADIO_SERVER_PORT"]) if os.getenv("GRADIO_SERVER_PORT") else None,
        share=False,
        show_error=True,
        inbrowser=True,
        allowed_paths=[str(OPTIMIZED_RUNS_ROOT.resolve())],
    )
