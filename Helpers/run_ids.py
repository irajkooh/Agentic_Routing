"""Create readable, local-time run identifiers shared by all run writers."""
from datetime import datetime
import uuid


def _local_time_and_offset(now):
    if now is None:
        local = datetime.now().astimezone()
    elif now.tzinfo is None:
        local = now.astimezone()
    else:
        local = now
    offset = local.strftime("%z")
    offset_text = f"{offset[:3]}:{offset[3:5]}" if len(offset) == 5 else "+00:00"
    return local, offset_text


def _unique_suffix(suffix):
    return suffix or uuid.uuid4().hex[:8]


def create_run_id(label="optimization", *, now=None, suffix=None):
    """Return ``YYYYMMDD HHMMSS-UTC offset ±HHMM-<label> <suffix>``."""
    local, offset_text = _local_time_and_offset(now)
    safe_label = "".join(char if char.isalnum() or char in "-_" else "-" for char in str(label))
    safe_label = safe_label.strip("-_") or "run"
    unique_suffix = _unique_suffix(suffix)
    timestamp = local.strftime("%Y%m%d %H%M%S")
    offset_text = offset_text.replace(":", "")
    return f"{timestamp}-UTC offset {offset_text}-{safe_label} {unique_suffix}"


def create_scenario_id(name, *, now=None, suffix=None):
    """Return a run-style local timestamped scenario name without a run label."""
    local, offset_text = _local_time_and_offset(now)
    safe_name = "".join(char if char.isalnum() or char in "-_" else "_" for char in str(name))
    safe_name = safe_name.strip("-_").lower()
    if not safe_name:
        raise ValueError("A scenario name must include at least one letter or number.")
    timestamp = local.strftime("%Y%m%d %H%M%S")
    offset_text = offset_text.replace(":", "")
    return f"{safe_name} {timestamp}-UTC offset {offset_text} {_unique_suffix(suffix)}"
