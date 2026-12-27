# Deployed model release

Three actual fitted estimators are shipped in this directory. All were fit on synthetic
history only, with chronological 80/20 day-split evaluation. The metadata records the
training data hash, feature schema, algorithm, timestamp, release ID, library versions,
sample counts, split boundaries, and checksums. metrics.json contains held-out metrics.

At inference the agents load this release using Backend/model_store.py and cache the
models in memory. There is no runtime training, including on cache miss. Missing, mixed,
or incompatible releases fail explicitly in predictive mode; deterministic mode can
still operate on supplied scenario values.

To train a candidate, activate .venv and run:

```bash
python -m Helpers.train_models --output-dir Trained-models/candidates/candidate
```

Inspect metrics and metadata before promotion. To replace the local deployed bundle,
stop the serving app, back up the existing release and run:

```bash
python -m Helpers.train_models --replace
```

Restart the app. Do not replace files in a running deployment. Commit the three approved
joblib artifacts plus their metadata and metrics together; CI verifies them before deployment.

Joblib uses pickle internally: only load assets from a trusted, approved repository/release.
A checksum detects accidental corruption, not a malicious replacement of the artifact and metadata.
The app never accepts uploaded serialized models. Artifacts were verified in the provided Linux
environment; use the pinned requirements on the target platform and rerun tests.

These synthetic models are illustrative, not validated or calibrated for real airline operations.

## Automatic inference selection

The app turns the prediction pipeline on when the applied scenario selects a weekend, sets weather
or congestion to something other than `0.3`, or sets `fuel_index` to something other than `1.0`.
At neutral settings it uses editable demand, flight-cost, and flight-risk table values directly.
Demand factor applies in either mode. A short explanation appears immediately after the user clicks
**Optimize routing**, before solving starts, and when a saved run is selected. Startup, preset
selection, and scenario edits do not display a run decision because there is no active run to
describe; the automatic checkbox continues to track scenario edits. The Runs tab records whether
model estimates were used and the scenario conditions that selected them. Changing this runtime mode
does not train or alter the approved model artifacts described above.

Chat has a separate answer cache for repeated knowledge-base questions. It is process-local, bounded
to 128 entries, and expires entries after five minutes. This cache is unrelated to the fitted-model
cache described above; it does not modify model artifacts, predictions, or optimization results.
