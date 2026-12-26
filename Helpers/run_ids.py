"""Create readable, local-time run identifiers shared by all run writers."""
from datetime import datetime
import uuid


def create_run_id(label="optimization", *, now=None, suffix=None):
    """Return ``YYYYMMDD-HH:MM:SS-UTC offset HH:MM-label label suffix``.

    The offset is shown as the magnitude requested by the UI naming format;
    the saved report separately retains an unambiguous UTC creation timestamp.
    """
    if now is None:
        local = datetime.now().astimezone()
    elif now.tzinfo is None:
        local = now.astimezone()
    else:
        local = now
    offset = local.strftime("%z")
    offset_text = f"{offset[1:3]}:{offset[3:5]}" if len(offset) == 5 else "00:00"
    safe_label = "".join(char if char.isalnum() or char in "-_" else "-" for char in str(label))
    safe_label = safe_label.strip("-_") or "run"
    unique_suffix = suffix or uuid.uuid4().hex[:8]
    return f"{local:%Y%m%d-%H:%M:%S}-UTC offset {offset_text}-{safe_label} label {unique_suffix}"
