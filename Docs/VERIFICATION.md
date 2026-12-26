# Verification

## Automated checks

Run the project test suite in its Python 3.12 virtual environment:

```bash
python -m pytest Tests -q
```

Run `.venv/bin/python -m pytest Tests -q` for the latest full result. The verified local-time run
reported 73 passing tests; warning counts can change with dependency versions.

The suite covers optimizer constraints and recovery, independent validation, model release
metadata and inference, prompt loading, scenario presets, preset creation from the Optimize tab, natural-language
flight-removal drafts and warnings, Chroma knowledge-base parsing and Chat grounding, source-change
fingerprints, and provider message construction,
provider fallback, the Gradio interface and callbacks, tab order, workflow diagram consistency,
UTF-8 CSV export, and plot exports. Plot tests check nine interactive HTML reports, nine SVG
previews, the offline Plotly runtime, run manifest, and ZIP archive.

## Synthetic baseline

- Baseline request: 800/800 passengers served, 0 unserved, $235,600 total cost, 8.13 hour mean journey.
- Atlanta closure without partial service: infeasible.
- Atlanta closure with explicitly authorized partial service: 530/800 served, 270 unserved, $153,300 cost, 7.89 hour mean journey.
- Demand and cost use synthetic linear regressions; delay uses a synthetic logistic regression. They are demonstration models, not evidence for operational aviation decisions.

## Runtime behavior

The app starts without an `Outputs/Runs/` folder. Each completed route run creates one run folder.
Its name begins with local time in `YYYYMMDDTHHMMSS±HHMM` form, making the numeric UTC offset
visible; report and scenario metadata also store the UTC creation time. Each run creates one
`Outputs/Runs/<run-id>/` folder with the solution, report, execution log, and `scenario.json` with
effective settings and exact input rows. Its `plots/` subfolder stores nine HTML reports, nine SVG
previews, `manifest.json`, the local Plotly JavaScript dependency, and `plots.zip`. A plot-generation
failure removes that run's output folder so an incomplete bundle cannot leave a partial run.
Generated `Outputs/Runs/` files are excluded from Git.

The Workflow tab is first and shows the workflow panel by default. Results and Chat follow Optimize
directly, in that order. Optional live LLM providers and
Hugging Face deployment require their own service configuration and are not exercised by the local
test suite. The warning count can change with dependency versions; warnings do not indicate failed
tests.
