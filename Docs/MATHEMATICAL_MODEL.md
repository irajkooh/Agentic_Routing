# Mathematical formulation

Let p be a feasible simple path between origin s and destination d. Integer variable x_p is the
passenger count assigned to p. Enumerate paths subject to max stops and fixed connection allowance.

Demand: sum(x_p for paths serving s,d) = D_sd.
Capacity: sum(x_p for paths containing leg e) <= floor(C_e * capacity_factor * (1-reserve)).
All x_p >= 0 and integer. Closure removes incident edges.

Per-path metrics: c_p is sum of incremental leg costs, h_p is sum of leg hours plus fixed
connection allowances, r_p is sum of leg delay probabilities (expected delayed legs, not the
probability of a delay). Minimize sum(x_p * round(100000 * (w_c*c_p/500 + w_t*h_p/12 + w_r*r_p/2))),
where weights are normalized to sum to one. Report the actual unrounded metric totals separately.

For a flight leg e, when synthetic predictions are enabled, the approved logistic-regression
artifact estimates p_e = sigmoid(beta_0 + beta_1*base_risk_e + beta_2*weather +
beta_3*congestion). When predictions are disabled, p_e is the `risk` value from the edited flight
table. The model is fitted offline using synthetic delay rows; its release metadata is under
`Trained-models/Risk/`.

If strict demand equality is infeasible and partial recovery was explicitly authorized,
use <= demand and maximize total served first, then minimize the integer weighted score at
the best attained service level. Only claim global lexicographic optimality if both solver
stages prove optimal. A time-limited feasible result is not proof of optimality.

This fixed-network model does not optimize aircraft rotations or timetabled connections.

The optional language model can summarize a planning note, propose scenario setting values as
reviewable JSON, or answer project help questions. The Scenario schema and deterministic backend
validate settings and solutions. Language-model output never calculates an objective value,
passenger allocation, solver status, or validation result.
