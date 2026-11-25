from datetime import datetime, timezone

from src.legal_session import deadline_decision


def test_deadline_decision_routes_past_deadline_to_follow_up():
    now = datetime(2026, 12, 2, tzinfo=timezone.utc)
    assert deadline_decision(datetime(2026, 12, 1, tzinfo=timezone.utc), now) == "follow_up_due"
    assert deadline_decision(datetime(2026, 12, 3, tzinfo=timezone.utc), now) == "scheduled"
