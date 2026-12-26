import json

import pytest

from Backend.schemas import Scenario
from LLMs import llm_factory
from Frontend.callbacks import apply_scenario_json


@pytest.mark.parametrize("provider", ["ollama", "openai"])
def test_scenario_conversion_uses_prompt_and_preserves_unspecified_fields(monkeypatch, provider):
    captured = {}

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            content = json.dumps({
                "scenario": {"demand_factor": 1.2, "weekend": True},
                "remove_flights": [{"origin": "ORD", "destination": "ATL"}],
                "warnings": ["Weather severity affects risk across the network."],
            })
            if provider == "ollama":
                return {"message": {"content": content}}
            return {"choices": [{"message": {"content": content}}]}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured["payload"] = kwargs["json"]
        return Response()

    monkeypatch.setattr(llm_factory.httpx, "post", fake_post)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OLLAMA_MODEL", "test-model")
    base = Scenario(request="Old note", weights=(40, 30, 30), max_stops=2, llm_provider=provider)

    result = llm_factory.convert_scenario_text(
        "Plan for a stormy weekend with demand 20% higher and no available flights from Chicago to Atlanta", base, provider,
        valid_airports=["ORD", "ATL"], available_flights=[{"origin":"ORD","destination":"ATL"}],
        airport_catalog=[{"code":"ORD","city":"Chicago"},{"code":"ATL","city":"Atlanta"}],
    )

    assert result.scenario.demand_factor == 1.2
    assert result.scenario.weekend is True
    assert result.scenario.weights == (40, 30, 30)
    assert result.scenario.max_stops == 2
    assert result.scenario.request == "Plan for a stormy weekend with demand 20% higher and no available flights from Chicago to Atlanta"
    assert result.remove_flights[0].origin == "ORD"
    assert result.warnings == ["Weather severity affects risk across the network."]
    assert captured["payload"]["messages"][0]["content"]
    normalized_prompt=" ".join(captured["payload"]["messages"][0]["content"].split())
    assert "Do not calculate or validate allocations" in normalized_prompt
    if provider == "openai":
        assert captured["payload"]["response_format"] == {"type": "json_object"}
    else:
        assert captured["payload"]["format"] == "json"
    payload=json.loads(captured["payload"]["messages"][1]["content"])
    assert payload["valid_airports"] == ["ATL", "ORD"]
    assert payload["available_flights"] == [{"origin":"ORD","destination":"ATL"}]
    assert payload["airport_city_codes"][0]["city"] == "Chicago"


def test_baseline_note_cannot_trigger_unrequested_predictions_or_flight_removal(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message":{"content":json.dumps({
                "scenario":{"use_predictions":True},
                "remove_flights":[{"origin":"ORD","destination":"ATL"}],
                "warnings":["Closed airport ORD for the entire scenario.",
                            "Weather severity increased to 0.5 for network-wide predictions."],
            })}}

    monkeypatch.setattr(llm_factory.httpx,"post",lambda *args,**kwargs:Response())
    note="Minimize routing cost, travel time and delay risk."
    result=llm_factory.convert_scenario_text(
        note,Scenario(use_predictions=False),"ollama",valid_airports=["ORD","ATL"],
        available_flights=[{"origin":"ORD","destination":"ATL"}],
    )
    assert result.scenario.use_predictions is False
    assert result.remove_flights==[]
    assert result.warnings==[]


def test_conversion_corrects_reversed_model_flight_removal_to_explicit_request(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message":{"content":json.dumps({
                "scenario":{},
                "remove_flights":[{"origin":"ATL","destination":"ORD"}],
                "warnings":[],
            })}}

    monkeypatch.setattr(llm_factory.httpx,"post",lambda *args,**kwargs:Response())
    result=llm_factory.convert_scenario_text(
        "No available flights from Chicago to Atlanta.",Scenario(),"ollama",
        valid_airports=["ORD","ATL"],
        available_flights=[{"origin":"ORD","destination":"ATL"}],
        airport_catalog=[{"code":"ORD","city":"Chicago"},{"code":"ATL","city":"Atlanta"}],
    )
    assert [(row.origin,row.destination) for row in result.remove_flights]==[("ORD","ATL")]
    assert any("Corrected the model's reversed flight direction" in warning for warning in result.warnings)


def test_conversion_warns_when_requested_directed_flight_is_not_in_current_table(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message":{"content":json.dumps({
                "scenario":{},
                "remove_flights":[{"origin":"ATL","destination":"ORD"}],
                "warnings":[],
            })}}

    monkeypatch.setattr(llm_factory.httpx,"post",lambda *args,**kwargs:Response())
    result=llm_factory.convert_scenario_text(
        "No available flights from Chicago to Atlanta.",Scenario(),"ollama",
        valid_airports=["ORD","ATL","LAX"],
        available_flights=[{"origin":"ORD","destination":"LAX"}],
        airport_catalog=[{"code":"ORD","city":"Chicago"},{"code":"ATL","city":"Atlanta"}],
    )
    assert result.remove_flights==[]
    assert any("ORD->ATL is not in the current Inputs table" in warning for warning in result.warnings)


@pytest.mark.parametrize("comment_location", ["scenario", "draft"])
def test_conversion_ignores_comment_annotations_with_review_warning(monkeypatch,comment_location):
    scenario={"weather":.9}
    payload={"scenario":scenario,"remove_flights":[],"warnings":[]}
    if comment_location=="scenario":
        scenario["comment"]="This is explanatory model text."
    else:
        payload["comment"]="This is explanatory model text."

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message":{"content":json.dumps(payload)}}

    monkeypatch.setattr(llm_factory.httpx,"post",lambda *args,**kwargs:Response())
    result=llm_factory.convert_scenario_text(
        "Stormy weather in Atlanta.",Scenario(),"ollama",valid_airports=["ATL"],
    )
    assert result.scenario.weather==.9
    assert any("comment" in warning and "Ignored unsupported" in warning for warning in result.warnings)


def test_scenario_conversion_rejects_missing_provider_and_invalid_json(monkeypatch):
    base = Scenario()
    with pytest.raises(ValueError, match="Select a configured"):
        llm_factory.convert_scenario_text("Weekend scenario", base, "none")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"message": {"content": '{"demand_factor": 9}'}}

    monkeypatch.setattr(llm_factory.httpx, "post", lambda *args, **kwargs: Response())
    with pytest.raises(ValueError, match="violates input limits"):
        llm_factory.convert_scenario_text("Increase demand", base, "ollama")


def test_ollama_conversion_timeout_has_local_model_guidance(monkeypatch):
    import httpx
    monkeypatch.setenv("OLLAMA_TIMEOUT_SECONDS","75")
    monkeypatch.setattr(
        llm_factory.httpx,"post",
        lambda *args,**kwargs: (_ for _ in ()).throw(httpx.ReadTimeout("slow model")),
    )
    with pytest.raises(ValueError,match="timed out after 75 seconds") as error:
        llm_factory.convert_scenario_text("Weekend demand",Scenario(),"ollama")
    assert "Check that Ollama is running and the selected model is loaded" in str(error.value)


def test_scenario_conversion_preserves_fields_the_user_did_not_mention(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            content=json.dumps({
                "scenario":{"weather":.9,"use_predictions":True,"closed_airport":"SEA",
                            "demand_factor":1.0,"spare_capacity":.1},
                "remove_flights":[{"origin":"ORD","destination":"ATL"}],
                "warnings":["Demand factor is set to 1.0 based on the note.",
                            "Spare capacity is set to 0.1 based on the note.",
                            "Time-window closure is approximated for the entire optimization."],
            })
            return {"message":{"content":content}}

    monkeypatch.setattr(llm_factory.httpx,"post",lambda *args,**kwargs:Response())
    result=llm_factory.convert_scenario_text(
        "Stormy weather in Atlanta; no ORD to ATL flight; Seattle closed 10-12 local.",
        Scenario(),"ollama",valid_airports=["ORD","ATL","SEA"],
        available_flights=[{"origin":"ORD","destination":"ATL"}],
    )
    assert result.scenario.weather==.9
    assert result.scenario.use_predictions is True
    assert result.scenario.closed_airport=="SEA"
    assert result.scenario.demand_factor==1
    assert result.scenario.spare_capacity==0
    assert len(result.warnings)==1 and "Time-window closure" in result.warnings[0]


def test_edited_scenario_json_applies_validated_values_to_controls():
    scenario = Scenario(request="High demand", demand_factor=1.2, weekend=True, time_limit=22)
    controls = apply_scenario_json(scenario.model_dump_json(),conversion_ready=True)
    assert len(controls) == 28
    assert controls[0] == "High demand"
    assert controls[10] == 1.2
    assert controls[12] is True
    assert controls[13] is True
    assert controls[17] == 22
    assert "Ready to optimize" in controls[24]
    assert "Prediction mode: ON" in controls[25]
    assert "Prediction decision: ON" in controls[26]


def test_apply_automatically_disables_predictions_for_neutral_model_inputs():
    scenario=Scenario(request="Use table values",use_predictions=True)
    controls=apply_scenario_json(scenario.model_dump_json(),conversion_ready=True)
    assert controls[12] is False
    assert "Prediction mode: OFF" in controls[25]
    assert "Prediction decision: OFF" in controls[26]


def test_scenario_draft_applies_flight_removals_and_surfaces_warnings():
    from Helpers.data_loader import load_inputs

    _, flights, demand = load_inputs()
    draft = {
        "scenario": Scenario(request="No Chicago to Atlanta service", weather=.9,
                             use_predictions=True, allow_partial=True).model_dump(mode="json"),
        "remove_flights": [{"origin":"ORD","destination":"ATL"}],
        "warnings": ["Weather severity affects predicted risk across the whole network."],
    }
    values = apply_scenario_json(json.dumps(draft),demand,flights,True)
    assert len(values)==28
    assert len(values[19])==len(flights)-1
    assert not ((values[19].origin=="ORD")&(values[19].destination=="ATL")).any()
    assert len(values[18])==len(demand)
    assert "Removed flight legs: ORD → ATL" in values[20]
    assert "Weather severity affects predicted risk across the whole network" in values[20]


def test_apply_empty_scenario_json_has_actionable_message():
    controls=apply_scenario_json("  ")
    assert len(controls)==28
    assert "Scenario JSON is empty" in controls[20]
    assert controls[21]["interactive"] is False
    assert controls[27]["interactive"] is False


def test_apply_rejects_json_until_convert_has_run():
    scenario=Scenario(request="Ready")
    controls=apply_scenario_json(scenario.model_dump_json(),conversion_ready=False)
    assert "Click Convert text to scenario JSON first" in controls[20]
    assert controls[21]["interactive"] is False
    assert controls[27]["interactive"] is False
