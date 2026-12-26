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
python -m Helpers.train_models --output-dir Optimized_Runs/Models/candidate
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
