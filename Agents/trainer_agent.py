"""Deterministic verification and loading of approved prediction models."""
from Backend.model_store import load_models


def trainer_agent(state):
    """Load approved artifacts before predictors; training is an offline operation."""
    scenario = state.get("scenario")
    if not scenario or not scenario.use_predictions:
        return {
            "model_status": {name: {"model": name, "action": "skipped",
                                    "reason": "scenario prediction mode is OFF"}
                             for name in ("Demand", "Cost", "Risk")},
            "execution_log": [
                "Trainer: skipped Demand, Cost, and Risk model checks because prediction mode is OFF."
            ],
        }
    loaded = load_models()
    if set(loaded) != {"Demand", "Cost", "Risk"}:
        raise RuntimeError("Trainer agent did not load all required models")
    from Backend.model_store import model_details
    results = {}
    for name in ("Demand", "Cost", "Risk"):
        _, metadata, _ = model_details(name)
        results[name] = {"model": name, "action": "loaded",
                         "reason": "approved release passed metadata, version, checksum, and estimator checks",
                         "release_id": metadata["release_id"]}
    log = [f"Trainer: {name} approved model loaded and verified (release {item['release_id']})."
           for name, item in results.items()]
    return {"model_status": results, "execution_log": log}
