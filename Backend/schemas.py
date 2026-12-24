from pydantic import BaseModel, Field, field_validator, model_validator
from math import isfinite
from typing import Literal

Code=str

class Flight(BaseModel):
    origin: Code
    destination: Code
    capacity: int = Field(ge=0,le=100000)
    cost: float = Field(ge=0,le=100000,allow_inf_nan=False)
    hours: float = Field(gt=0,le=100,allow_inf_nan=False)
    risk: float = Field(ge=0,le=1,allow_inf_nan=False)

    @model_validator(mode="after")
    def no_loop(self):
        if self.origin == self.destination:
            raise ValueError("Flight endpoints must differ")
        return self

class Demand(BaseModel):
    origin: Code
    destination: Code
    passengers: int = Field(ge=0,le=100000)

    @model_validator(mode="after")
    def no_loop(self):
        if self.origin == self.destination:
            raise ValueError("Demand endpoints must differ")
        return self

class Scenario(BaseModel):
    request: str = Field(default="",max_length=3000)
    weights: tuple[float,float,float] = (50,30,20)
    spare_capacity: float = Field(default=0,ge=0,le=.95)
    max_stops: int = Field(default=1,ge=0,le=3)
    max_hours: float = Field(default=12,gt=0,le=100)
    connection_hours: float = Field(default=1,ge=0,le=10)
    closed_airport: str = "None"
    capacity_factor: float = Field(default=1,ge=0,le=1)
    demand_factor: float = Field(default=1,ge=0,le=5)
    allow_partial: bool = False
    use_predictions: bool = False
    weekend: bool = False
    weather: float = Field(default=.3,ge=0,le=1)
    congestion: float = Field(default=.3,ge=0,le=1)
    fuel_index: float = Field(default=1,ge=.5,le=2)
    llm_provider: Literal["none","ollama","openai"] = "none"
    time_limit: float = Field(default=15,gt=0,le=60)

    @field_validator("weights")
    @classmethod
    def valid_weights(cls, v):
        if any(not isfinite(w) or w < 0 for w in v) or sum(v)<=0:
            raise ValueError("Use finite nonnegative weights with at least one positive")
        return v

    @property
    def normalized_weights(self):
        return tuple(w/sum(self.weights) for w in self.weights)


class FlightRemoval(BaseModel):
    origin: Code
    destination: Code

    @model_validator(mode="after")
    def no_loop(self):
        if self.origin == self.destination:
            raise ValueError("A removed flight must have different endpoints")
        return self


class ScenarioDraft(BaseModel):
    """Reviewable LLM interpretation plus explicit synthetic network edits."""
    scenario: Scenario
    remove_flights: list[FlightRemoval] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def parse_records(flights, demands, airports):
    allowed=set(airports)
    fs=[Flight.model_validate(r).model_dump() for r in flights]
    ds=[Demand.model_validate(r).model_dump() for r in demands]
    for label, records in [("flight",fs),("demand",ds)]:
        keys=[(r["origin"],r["destination"]) for r in records]
        if len(set(keys)) != len(keys):
            raise ValueError(f"Duplicate {label} origin-destination pairs")
        if any(a not in allowed or b not in allowed for a,b in keys):
            raise ValueError(f"Unknown airport in {label} data")
    if not fs or not ds:
        raise ValueError("Provide at least one flight and demand row")
    return fs,ds
