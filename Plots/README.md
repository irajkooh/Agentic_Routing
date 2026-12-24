# Plot exports

`plot_manager.py` creates nine interactive HTML reports and matching SVG previews for each
routing run. Each bundle includes a local Plotly runtime, a manifest, and a ZIP archive.

The app does not create a run directory on startup. On the first successful optimization,
`Plots/Runs/` is created automatically and receives a timestamped directory containing that run's
reports. Generated run directories are excluded from Git. Open the HTML charts or SVG previews
inside the timestamped run folder; each optimization is kept in its own folder. Open an SVG in
VS Code to use the interactive viewer toolbar for zoom and pan. In an SVG with a legend, run
`SVG: Allow Scripts` once for that tab to enable clicking legend entries to hide or show their
matching series.
