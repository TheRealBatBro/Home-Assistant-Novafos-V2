"""The data a user is asked to share must hold one day and no identifiers."""
from datetime import date
import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "login_tool", Path(__file__).parent.parent / "tools" / "login.py"
)
login = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(login)


def test_dump_keeps_one_day_and_removes_identifiers():
    raw = {
        "DeviceId": "secret-1",
        "meterNumber": "secret-2",
        "consumptions": [
            {"sd": "2026-12-03T12:00:00Z", "vol": 1, "mq": "Measured"},
            {"sd": "2026-12-04T12:00:00Z", "vol": 2, "mq": "Estimated", "id": "secret-3"},
        ],
    }
    out = login.redact(login.only_day(raw, date(2026, 12, 4)))
    assert out["consumptions"] == [
        {"sd": "2026-12-04T12:00:00Z", "vol": 2, "mq": "Estimated", "id": "<removed>"}
    ]
    assert "secret" not in str(out)
