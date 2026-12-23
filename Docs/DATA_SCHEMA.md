# Synthetic data schema

- airports.csv: airport (unique IATA-style code), city, role (source, hub, destination).
- flights.csv: origin, destination, capacity (integer seats), cost (USD per passenger),
  hours (flight duration), risk (delay probability 0–1). Unique directed leg.
- demand.csv: origin, destination, passengers (integer). Unique OD pair.
- historical_bookings.csv: day, origin, destination, base, weekend, passengers.
- historical_delays.csv: day, origin, destination, base_risk, weather, congestion, delayed.
- historical_costs.csv: day, origin, destination, base_cost, fuel_index, cost.

All records except geographic identifiers are fictional and generated deterministically via
`python -m Helpers.data_generator`. Data/Config holds default examples; Scenario class defines
the validated runtime defaults. UI table edits are session inputs, not permanent dataset writes.
