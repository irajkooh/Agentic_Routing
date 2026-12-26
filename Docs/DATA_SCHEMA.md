# Synthetic data schema

- airports.csv: airport (unique IATA-style code), city, role (source, hub, destination).
- flights.csv: origin, destination, capacity (integer seats), cost (USD per passenger),
  hours (flight duration), risk (delay probability 0–1). Unique directed leg. With synthetic
  predictions off, this risk is used as entered. With predictions on, it is the base-risk feature
  for the approved logistic-regression model, alongside scenario weather and congestion.
- demand.csv: origin, destination, passengers (integer). Unique OD pair.
- historical_bookings.csv: day, origin, destination, base, weekend, passengers.
- historical_delays.csv: day, origin, destination, base_risk, weather, congestion, delayed.
- historical_costs.csv: day, origin, destination, base_cost, fuel_index, cost.

All records except geographic identifiers are fictional and generated deterministically via
`python -m Helpers.data_generator`. Data/Config holds default examples; Scenario class defines
the validated runtime defaults. UI table edits are session inputs, not permanent dataset writes.

Editable scenario presets are JSON files under the project-root `Scenarios/` folder. Edit these
files before launching, or create one from the Optimize tab using its current settings and input tables.
The Optimize tab preset selector loads saved values for optimization.
Each preset contains a profile
name, a planning request, and a `scenario` object validated against `Backend.schemas.Scenario`.
Users can select a preset or ask an enabled LLM provider to convert a free-text planning note into
a reviewable draft. A draft can adjust scenario settings and remove explicitly named directed flight
legs. Time-window airport closures are conservatively applied for the entire optimization and
clearly identified in warnings because this pilot has no flight-instance timetable. The user reviews
the JSON before applying it. Conversion does not create flight records, passenger allocations, or
solver results.
`Scenarios/README.md` documents the meaning, units, range, and example for each editable field;
The Optimize tab repeats the key field descriptions in a collapsed guide.

After optimization, `Outputs/Runs/<run-id>/scenario.json` records the selected preset, effective
scenario settings, and exact flight and demand rows submitted for that run. The same run folder
contains the solution, report, and execution log.
The route allocation CSV uses UTF-8 with a BOM so spreadsheet apps preserve route arrows.
