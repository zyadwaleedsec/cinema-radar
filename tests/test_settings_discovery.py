"""New users get discovery by default; filter edits must not flip activation."""

from __future__ import annotations

import json

import i18n
import strings
from handlers.common import ensure_default_subscription
from handlers.settings import ALL_EVENT_TYPES, _subscription_values


def test_filter_edits_never_activate_alerts():
    # No row yet, or a row the user switched off: editing filters must not
    # silently opt them back in.
    assert _subscription_values(None)["active"] is False
    assert (
        _subscription_values({"active": 0, "branch_ids": "[]", "event_types": '["NEW_MOVIE"]'})[
            "active"
        ]
        is False
    )


def test_activation_happens_only_through_the_explicit_toggle():
    assert _subscription_values({"active": 0}, active=True)["active"] is True
    assert _subscription_values({"active": 1}, active=False)["active"] is False


def test_saving_a_filter_clears_a_stale_hall_type():
    values = _subscription_values(
        {"active": 1, "branch_ids": "[]", "event_types": '["NEW_MOVIE"]', "hall_type": "IMAX"}
    )

    assert values["hall_type"] is None


def test_filters_chosen_while_off_are_remembered():
    values = _subscription_values(
        {"active": 0, "branch_ids": '["vox:madina"]', "event_types": '["NEW_MOVIE"]'}
    )

    assert values["active"] is False
    assert values["branch_ids"] == ["vox:madina"]
    assert values["event_types"] == ["NEW_MOVIE"]


async def test_new_user_gets_an_active_default_subscription(db):
    user = await db.get_or_create_user(555, watch_limit=2)

    await ensure_default_subscription(db, int(user["id"]))

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None and sub["active"] == 1
    assert json.loads(sub["branch_ids"]) == []
    assert json.loads(sub["event_types"]) == list(ALL_EVENT_TYPES)


async def test_simplified_migration_widens_types_and_restores_seat_alerts(db):
    user = await db.get_or_create_user(557, watch_limit=2)
    await db.upsert_subscription(int(user["id"]), ["vox:x"], ["NEW_MOVIE"], None, True)
    await db.update_user_settings(int(user["id"]), notify_cancellations=0)
    await db.set_subscription_delivery(int(user["id"]), "daily")
    await db.execute("DELETE FROM bot_meta WHERE key = 'settings_simplified_v1'")

    await db.init_schema()

    sub = await db.get_subscription(int(user["id"]))
    assert sub is not None
    assert json.loads(sub["event_types"]) == list(ALL_EVENT_TYPES)
    assert sub["delivery"] == "hourly"
    refreshed = await db.get_or_create_user(557, watch_limit=2)
    assert refreshed["notify_cancellations"] == 1


async def test_default_subscription_never_overrides_an_existing_choice(db):
    user = await db.get_or_create_user(556, watch_limit=2)
    await db.upsert_subscription(int(user["id"]), ["vox:x"], ["NEW_MOVIE"], None, False)

    await ensure_default_subscription(db, int(user["id"]))

    sub = await db.get_subscription(int(user["id"]))
    assert sub["active"] == 0
    assert json.loads(sub["event_types"]) == ["NEW_MOVIE"]


def test_settings_explains_how_to_turn_alerts_on():
    i18n.set_language("ar")
    try:
        off = strings.settings_text(False)
        on = strings.settings_text(True)

        assert "فعّل تنبيهات الأفلام والمواعيد" in off
        assert "فعّل تنبيهات الأفلام والمواعيد" not in on
        assert "تنبيهات الأفلام والمواعيد: مقفولة" in off
    finally:
        i18n.set_language("ar")


def test_help_and_onboarding_mention_discovery_alerts():
    i18n.set_language("ar")
    try:
        assert "تنبيهات الأفلام والمواعيد" in strings.help_text()
        assert "تنبيهات الأفلام والمواعيد" in strings.onboard_alerts()
        assert "المواعيد" in strings.BTN_DISCOVERY_ALERTS
    finally:
        i18n.set_language("ar")


def test_english_copy_uses_the_same_wording():
    i18n.set_language("en")
    try:
        assert "Movie and showtime alerts" in strings.help_text()
        assert "Movie and showtime alerts" in strings.onboard_alerts()
        assert "showtime" in strings.BTN_DISCOVERY_ALERTS.lower()
        assert "Movie and showtime alerts: on" in strings.settings_text(True, "en")
    finally:
        i18n.set_language("ar")
