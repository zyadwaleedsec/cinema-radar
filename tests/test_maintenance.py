"""Periodic database housekeeping."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest


@pytest.mark.asyncio
async def test_run_maintenance_vacuums_weekly(db):
    first = await db.run_maintenance(
        vacuum_days=7,
        now=datetime(2026, 11, 9, tzinfo=UTC),
    )
    assert first["vacuumed"] is True
    assert first["checkpointed"] is True
    assert set(first) == {"vacuumed", "checkpointed"}

    # A restart within the vacuum window must not vacuum again.
    again = await db.run_maintenance(
        vacuum_days=7,
        now=datetime(2026, 11, 10, tzinfo=UTC),
    )
    assert again["vacuumed"] is False

    # After the window it runs again.
    later = await db.run_maintenance(
        vacuum_days=7,
        now=datetime(2026, 11, 17, tzinfo=UTC),
    )
    assert later["vacuumed"] is True
