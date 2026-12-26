from datetime import datetime, timedelta, timezone

from Helpers.run_ids import create_run_id, create_scenario_id


def test_scenario_name_uses_run_timestamp_and_utc_offset_without_run_label():
    local = datetime(2026, 12, 26, 11, 6, 50, tzinfo=timezone(timedelta(hours=-6)))
    name = create_scenario_id("Winter Storm", now=local, suffix="ccb27512")
    assert name == "winter_storm 20261226 11:06:50-UTC offset -06:00 ccb27512"
    assert "optimization" not in name


def test_run_id_format_is_unchanged():
    local = datetime(2026, 12, 26, 11, 6, 50, tzinfo=timezone(timedelta(hours=-6)))
    assert create_run_id(now=local, suffix="ccb27512") == (
        "20261226 11:06:50-UTC offset -06:00-optimization ccb27512"
    )
