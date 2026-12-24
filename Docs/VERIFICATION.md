# Verification

## Automated checks

Run the project test suite in its Python 3.12 virtual environment:

```bash
python -m pytest Tests -q
```

Latest local run: 27 tests passed, with 12 upstream deprecation warnings from Gradio and FastAPI.

The suite covers optimizer constraints and recovery, independent validation, model release
metadata and inference, prompt loading, the Gradio interface and callbacks, workflow diagram
consistency, and plot exports. Plot tests check nine interactive HTML reports, nine SVG previews,
the offline Plotly runtime, run manifest, and ZIP archive.

## Synthetic baseline

- Baseline request: 800/800 passengers served, 0 unserved, $235,600 total cost, 8.13 hour mean journey.
- Atlanta closure without partial service: infeasible.
- Atlanta closure with explicitly authorized partial service: 530/800 served, 270 unserved, $153,300 cost, 7.89 hour mean journey.
- Demand and cost use synthetic linear regressions; delay uses a synthetic logistic regression. They are demonstration models, not evidence for operational aviation decisions.

## Runtime behavior

The app starts without a `Plots/Runs/` folder. Each completed route run creates the folder if
needed, then saves a unique timestamped directory with nine HTML reports, nine SVG previews,
`manifest.json`, the local Plotly JavaScript dependency, and `plots.zip`.
`Plots/` contains current SVG previews and the browser gallery; current HTML charts and their
local Plotly runtime are in `Plots/html/`. Both output directories are generated and
excluded from Git.

The local app was started successfully with automatic browser launch. The Gradio 5.50.0 test run
reports upstream deprecation warnings for APIs scheduled to change in Gradio 6; the current pinned
version still passes. Optional live LLM providers and Hugging Face deployment require their own
service configuration and are not exercised by the local test suite.
