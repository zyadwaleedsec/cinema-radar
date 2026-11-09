"""Daily snapshots and bounded history tables."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from datetime import date as date_cls

from db import utc_now_iso
from stats import StatsService, _bar


async def test_record_daily_prunes_old_broadcast_keys(db, test_settings):
    old = (datetime.now(UTC) - timedelta(days=200)).isoformat(timespec="seconds")
    fresh = utc_now_iso()
    await db.execute(
        "INSERT INTO broadcast_log (event_key, created_at) VALUES (?, ?), (?, ?)",
        ("old", old, "fresh", fresh),
    )

    await StatsService(db, test_settings).record_daily()

    rows = await db.fetchall("SELECT event_key FROM broadcast_log")
    assert [row["event_key"] for row in rows] == ["fresh"]


def test_bar_scales_to_the_week_peak():
    lines = _bar([("01", 0), ("02", 4), ("03", 8)]).splitlines()
    assert lines[0].endswith("0")
    assert lines[1].count("█") == 4
    assert lines[2].count("█") == 8


async def test_daily_charts_fill_missing_days_with_zero(db, test_settings):
    today = date_cls.today()
    await db.set_daily_snapshot(
        today.isoformat(), alerts_sent=5, active_watches=2, active_users=3
    )
    charts = await StatsService(db, test_settings)._daily_charts(7)

    alerts = charts["alerts"].splitlines()
    assert len(alerts) == 7
    assert alerts[-1].endswith("5")
    assert all(line.endswith("0") for line in alerts[:-1])
