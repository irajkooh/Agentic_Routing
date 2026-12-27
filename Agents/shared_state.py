from typing import TypedDict, Annotated, Any
from operator import add
from Backend.schemas import Scenario

class RoutingState(TypedDict,total=False):
    scenario: Scenario
    airports: list[str]
    raw_flights: list[dict]
    raw_demand: list[dict]
    plan: str
    flights: list[dict]
    network: Any
    demand: list[dict]
    risks: dict
    costs: dict
    routes: list[dict]
    solution: dict
    validation: dict
    partial: bool
    retry_count: int
    execution_log: Annotated[list[str],add]
    final_report: str
    scenario_profile: dict[str, Any]
    model_status: dict[str, Any]
    exports: dict[str,str]
