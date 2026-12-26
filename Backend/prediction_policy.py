"""Deterministic rule for selecting the synthetic prediction pipeline."""


def should_use_predictions(*, weekend, weather, congestion, fuel_index):
    """Enable model estimates when a scenario changes a model input.

    The scenario defaults (weekday, weather/congestion severity 0.3, fuel index
    1.0) represent the neutral pilot case. Demand factor is applied in either
    mode and therefore does not select the prediction pipeline.
    """
    return bool(
        weekend
        or abs(float(weather) - 0.3) > 1e-9
        or abs(float(congestion) - 0.3) > 1e-9
        or abs(float(fuel_index) - 1.0) > 1e-9
    )


def prediction_mode_details(*, weekend, weather, congestion, fuel_index):
    """Explain the automatic prediction decision in user-facing language."""
    enabled = should_use_predictions(
        weekend=weekend, weather=weather, congestion=congestion, fuel_index=fuel_index
    )
    reasons = []
    if weekend:
        reasons.append("weekend is selected")
    if abs(float(weather) - 0.3) > 1e-9:
        reasons.append(f"weather severity is {float(weather):g} (default 0.3)")
    if abs(float(congestion) - 0.3) > 1e-9:
        reasons.append(f"congestion is {float(congestion):g} (default 0.3)")
    if abs(float(fuel_index) - 1.0) > 1e-9:
        reasons.append(f"fuel index is {float(fuel_index):g} (default 1.0)")
    if enabled:
        why = "Predictions were turned on because " + ", ".join(reasons) + "."
        effect = (
            "The synthetic models estimate demand, cost, and risk from the editable tables "
            "and these scenario settings before route optimization."
        )
    else:
        why = (
            "Predictions stayed off because weekend is off, weather and congestion are at 0.3, "
            "and fuel index is at 1.0."
        )
        effect = (
            "The optimizer uses editable table values directly; the demand multiplier still applies."
        )
    return {"enabled": enabled, "why": why, "effect": effect}


def prediction_notice(*, weekend, weather, congestion, fuel_index):
    """Markdown notice suitable for the completed optimization result."""
    details = prediction_mode_details(
        weekend=weekend, weather=weather, congestion=congestion, fuel_index=fuel_index
    )
    mode = "ON" if details["enabled"] else "OFF"
    return (
        f"### Prediction decision: {mode}\n\n"
        f"**Why:** {details['why']}\n\n"
        f"**What it means:** {details['effect']}"
    )
