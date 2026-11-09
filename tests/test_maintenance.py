"""Periodic database housekeeping."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest


@pytest.mark.asyncio
async def test_run_maintenance_prunes_alerts_and_vacuums_weekly(db):
    user = await db.get_or_create_user(500)
    user_id = int(user["id"])
    await db.increment_discovery_count(user_id, "2020-01-01")
    await db.increment_discovery_count(user_id, "2030-01-01")

    first = await db.run_maintenance(
        discovery_alert_days=30,
        vacuum_days=7,
        now=datetime(2026, 11, 9, tzinfo=UTC),
    )
    assert first["discovery_alerts_deleted"] == 1
    assert first["vacuumed"] is True
    assert first["checkpointed"] is True
    assert await db.get_discovery_count(user_id, "2020-01-01") == 0
    assert await db.get_discovery_count(user_id, "2030-01-01") == 1

    # A restart within the vacuum window must not vacuum again.
    again = await db.run_maintenance(
        discovery_alert_days=30,
        vacuum_days=7,
        now=datetime(2026, 11, 10, tzinfo=UTC),
    )
    assert again["vacuumed"] is False

    # After the window it runs again.
    later = await db.run_maintenance(
        discovery_alert_days=30,
        vacuum_days=7,
        now=datetime(2026, 11, 17, tzinfo=UTC),
    )
    assert later["vacuumed"] is True
