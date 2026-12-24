# Plot exports

`Helpers/plot_manager.py` creates nine interactive HTML reports and matching SVG previews for each
routing run. Each bundle includes a local Plotly runtime, a manifest, and a ZIP archive.
The first report, `01_network`, maps each synthetic US airport to its geographic location and draws
the available flight legs; after optimization, allocated seat load controls each line's width.

The app does not create a run directory on startup. On the first successful optimization,
`Outputs/Runs/<run-id>/` is created and its `plots/` subfolder receives the charts. The run ID starts
with local time and its numeric UTC offset (`YYYYMMDDTHHMMSS±HHMM`). The plot folder
shares its parent run ID with the allocation, scenario snapshot, report, and log. Generated run
directories are excluded from Git. In VS Code, single-click an HTML report in the Explorer to open
it in Chrome; the workspace recommends the Open HTML in Browser extension. Open an SVG in VS Code
to use the interactive viewer toolbar for zoom and pan. In an SVG
with a legend, run
`SVG: Allow Scripts` once for that tab to enable clicking legend entries to hide or show their
matching series.
