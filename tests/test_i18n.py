"""The bilingual interface: catalog parity, the gate, and versioning."""

from __future__ import annotations

import inspect
import re
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from aiogram.types import Chat, Message, User

import deeplinks
import freshness
import i18n
import middleware
import strings
import version
from middleware import LanguageMiddleware
from ui import render
from ui.screen import Screen

ARABIC = re.compile(r"[\u0600-\u06FF]")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _message(user_id: int, text: str = "/start", language_code: str = "en") -> Message:
    return Message(
        message_id=1,
        date=datetime.fromtimestamp(0, UTC),
        chat=Chat(id=user_id, type="private"),
        from_user=User(
            id=user_id,
            is_bot=False,
            first_name="Tester",
            language_code=language_code,
        ),
        text=text,
    )


@pytest.fixture(autouse=True)
def _reset_picker_cooldown():
    middleware._picker_sent.clear()
    yield
    middleware._picker_sent.clear()


# --------------------------------------------------------------------- catalogs


def test_catalogs_expose_the_same_public_functions():
    ar = i18n.for_language("ar")
    en = i18n.for_language("en")
    public = {
        name
        for name, value in vars(ar).items()
        if not name.startswith("_") and inspect.isfunction(value)
    }
    mirror = {
        name
        for name, value in vars(en).items()
        if not name.startswith("_") and inspect.isfunction(value)
    }
    assert public == mirror


def test_catalog_signatures_never_drift():
    ar = i18n.for_language("ar")
    en = i18n.for_language("en")
    for name in sorted(vars(ar)):
        if name.startswith("_"):
            continue
        left = getattr(ar, name)
        if not inspect.isfunction(left):
            continue
        assert inspect.signature(left) == inspect.signature(getattr(en, name)), name


def test_both_catalogs_declare_their_identity():
    assert i18n.for_language("ar").CODE == "ar"
    assert i18n.for_language("en").CODE == "en"
    assert i18n.for_language("ar").RTL is True
    assert i18n.for_language("en").RTL is False
    assert i18n.LANGUAGE_NAMES == {"ar": "العربية", "en": "English"}


def test_english_copy_has_no_arabic_except_the_bilingual_picker():
    en = i18n.for_language("en")
    for name, value in vars(en).items():
        if name.startswith("_") or name in {"NAME", "BTN_ARABIC"}:
            continue
        if isinstance(value, str):
            assert not ARABIC.search(value), f"{name} leaks Arabic"
        elif isinstance(value, (tuple, list)):
            for item in value:
                items = item if isinstance(item, tuple) else (item,)
                for part in items:
                    if isinstance(part, str):
                        assert not ARABIC.search(part), f"{name} leaks Arabic"

    # Every zero-argument screen is pure English; the picker is intentionally
    # bilingual so a brand-new user can recognize their own language.
    for name, value in vars(en).items():
        if name.startswith("_") or not inspect.isfunction(value):
            continue
        signature = inspect.signature(value)
        if any(
            parameter.default is inspect.Parameter.empty
            for parameter in signature.parameters.values()
        ):
            continue
        result = value()
        if name != "language_screen" and isinstance(result, str):
            assert not ARABIC.search(result), f"{name}() leaks Arabic"

    assert ARABIC.search(en.language_screen())


def test_normalize_handles_telegram_locales():
    assert i18n.normalize("ar") == "ar"
    assert i18n.normalize("ar-EG") == "ar"
    assert i18n.normalize("en") == "en"
    assert i18n.normalize("en-US") == "en"
    assert i18n.normalize("en_GB") == "en"
    assert i18n.normalize("fr") == "ar"
    assert i18n.normalize("") == "ar"
    assert i18n.normalize(None) == "ar"


def test_use_is_scoped_and_always_restored():
    i18n.set_language("ar")
    with i18n.use("en"):
        assert i18n.get_language() == "en"
        assert strings.BTN_BACK == i18n.for_language("en").BTN_BACK
    assert i18n.get_language() == "ar"
    assert strings.BTN_BACK == i18n.for_language("ar").BTN_BACK


def test_onboarding_copy_is_resolved_per_language():
    from handlers import common

    assert all(isinstance(name, str) for name in common.ONBOARD_SCREENS)
    i18n.set_language("en")
    try:
        for name in common.ONBOARD_SCREENS:
            screen = getattr(strings, name)
            text = screen("Tester") if name == "onboard_intro" else screen()
            assert not ARABIC.search(text), name
    finally:
        i18n.set_language("ar")


def test_admin_language_defaults_to_arabic():
    i18n.set_admin_language("en")
    try:
        assert i18n.admin_language() == "en"
        asser = i18n.for_language(i18n.admin_language())
        assert asser.CODE == "en"
    finally:
        i18n.set_admin_language("ar")
    assert i18n.admin_language() == "ar"


# ------------------------------------------------------------------------- gate


@pytest.mark.asyncio
async def test_first_message_is_blocked_by_the_language_picker(db, test_settings):
    deeplinks.clear()
    event = _message(5, "/start b12")
    visited = False
    answers: list[str] = []

    async def handler(event, data):
        nonlocal visited
        visited = True

    async def fake_answer(self, text, **kwargs):
        answers.append(text)

    gate = LanguageMiddleware(db, test_settings)
    with patch.object(Message, "answer", fake_answer):
        await gate(handler, event, {"event_from_user": event.from_user})

    assert visited is False
    assert answers and "Choose your language" in answers[0]
    assert deeplinks.take(5) == "b12"


@pytest.mark.asyncio
async def test_deep_link_payload_is_only_parked_until_language_is_chosen(db, test_settings):
    deeplinks.clear()
    event = _message(6, "/start w42")

    async def handler(event, data):
        pass

    async def fake_answer(self, text, **kwargs):
        pass

    gate = LanguageMiddleware(db, test_settings)
    with patch.object(Message, "answer", fake_answer):
        await gate(handler, event, {"event_from_user": event.from_user})

    await db.set_user_language(6, "en")
    await db.record_user_consent(6, "en", test_settings.free_watch_limit, 1)
    seen: dict[str, object] = {}

    async def chosen(event, data):
        seen.update(data)

    with patch.object(Message, "answer", fake_answer):
        await gate(chosen, event, {"event_from_user": event.from_user})

    assert seen["lang"] == "en"
    assert i18n.get_language() == "en"
    assert deeplinks.take(6) == "w42"


@pytest.mark.asyncio
async def test_deep_link_is_parked_when_language_is_set_but_onboarding_is_not(db, test_settings):
    from handlers import common

    deeplinks.clear()
    event = _message(8, "/start w42")
    await db.get_or_create_user(8, watch_limit=test_settings.free_watch_limit)
    await db.set_user_language(8, "en")

    class FakeState:
        async def clear(self):
            pass

    sent: list[str] = []

    async def fake_send(message, text, keyboard=None, photo_url=None):
        sent.append(text)

    with patch.object(common, "send", fake_send):
        await common.start(event, FakeState(), db, test_settings)

    assert sent
    assert deeplinks.take(8) == "w42"


@pytest.mark.asyncio
async def test_admin_sees_the_picker_on_start(db, test_settings):
    event = _message(test_settings.admin_id, "/start")
    called = False
    answers: list[str] = []

    async def handler(event, data):
        nonlocal called
        called = True

    async def fake_answer(self, text, **kwargs):
        answers.append(text)

    gate = LanguageMiddleware(db, test_settings)
    with patch.object(Message, "answer", fake_answer):
        await gate(handler, event, {"event_from_user": event.from_user})

    assert called is False
    assert answers and "Choose your language" in answers[0]


@pytest.mark.asyncio
async def test_admin_keeps_hidden_commands_before_choosing(db, test_settings):
    event = _message(test_settings.admin_id, "/status")
    await db.record_user_consent(test_settings.admin_id, "", test_settings.free_watch_limit, 1)
    called = False

    async def handler(event, data):
        nonlocal called
        called = True

    gate = LanguageMiddleware(db, test_settings)
    await gate(handler, event, {"event_from_user": event.from_user})

    assert called is True
    assert i18n.get_language() == "ar"


@pytest.mark.asyncio
async def test_language_picker_is_throttled_for_language_less_accounts(db, test_settings):
    event = _message(9)
    answers: list[str] = []

    async def handler(event, data):
        pass

    async def fake_answer(self, text, **kwargs):
        answers.append(text)

    gate = LanguageMiddleware(db, test_settings)
    with patch.object(Message, "answer", fake_answer):
        await gate(handler, event, {"event_from_user": event.from_user})
        await gate(handler, event, {"event_from_user": event.from_user})

    assert len(answers) == 1


@pytest.mark.asyncio
async def test_picker_goes_straight_home_even_for_existing_users(db, test_settings):
    from handlers import language

    await db.get_or_create_user(7)
    await db.mark_user_onboarded(7)
    await db.record_user_consent(7, "ar", test_settings.free_watch_limit, 1)

    class FakeState:
        async def clear(self):
            pass

    class FakeCallback:
        data = "lang:set:en"
        message = object()
        from_user = User(id=7, is_bot=False, first_name="Tester")

    edits: list[str] = []
    answers: list[str | None] = []

    async def fake_edit(callback, text, keyboard=None, photo_url=None):
        edits.append(text)

    async def fake_answer(callback, text=None, alert=False):
        answers.append(text)

    with (
        patch.object(language, "edit", fake_edit),
        patch.object(language, "answer", fake_answer),
    ):
        await language.language_chosen(FakeCallback(), FakeState(), db, test_settings)

    assert edits and "Welcome, Tester" in edits[0]
    assert not ARABIC.search(edits[0])
    assert answers == [i18n.for_language("en").language_saved()]
    user = await db.get_user(7)
    assert user is not None and user["onboarded"] == 1


@pytest.mark.asyncio
async def test_language_change_from_settings_returns_to_settings(db, test_settings):
    from handlers import language

    user = await db.get_or_create_user(8)
    await db.mark_user_onboarded(8)
    await db.record_user_consent(8, "ar", test_settings.free_watch_limit, 1)
    await db.set_user_language(8, "ar")

    class FakeState:
        async def clear(self):
            pass

    class FakeCallback:
        data = "lang:set:en:s"
        message = object()
        from_user = User(id=8, is_bot=False, first_name="Tester")

    edits: list[object] = []

    async def fake_edit(callback, text, keyboard=None, photo_url=None):
        edits.append(keyboard)

    async def fake_answer(callback, text=None, alert=False):
        pass

    with (
        patch.object(language, "edit", fake_edit),
        patch.object(language, "answer", fake_answer),
    ):
        await language.language_chosen(FakeCallback(), FakeState(), db, test_settings)

    assert edits, "settings screen was not re-rendered"
    callbacks = {
        button.callback_data
        for row in edits[0].inline_keyboard
        for button in row
        if button.callback_data
    }
    assert {"set:disc", "set:lang", "set:advanced"} <= callbacks
    sub = await db.get_subscription(int(user["id"]))
    assert sub is None or sub["active"] == 0
    i18n.set_language("ar")


def test_freshness_state_is_rendered_in_the_current_language():
    try:
        i18n.set_language("en")
        freshness.begin()
        freshness.note("vox", 15 * 60)
        english = render._decorate(Screen(text="menu")).text
        assert "Data for VOX is stale" in english

        i18n.set_language("ar")
        freshness.begin()
        freshness.note("premiere", 15 * 60)
        arabic = render._decorate(Screen(text="menu")).text
        assert "بيانات بريمير" in arabic
    finally:
        freshness.reset()
        i18n.set_language("ar")


def test_cinema_name_is_parenthesized_and_localized():
    ar = i18n.for_language("ar")
    en = i18n.for_language("en")

    # Branded strings use the localized parenthesized name.
    assert ar.reason_label("http_429") == "(فوكس) محدّد الطلبات (429) — rate limit"
    assert "(فوكس)" in ar.admin_upstream_down(
        "network", ar.format_place("vox / mall-of-egypt"), "2026-11-04 12:00:00", 75
    )
    assert "(فوكس)" in ar.admin_upstream_recovered(5)
    assert ar.format_place("vox / mall-of-egypt") == "(فوكس) / mall-of-egypt"
    assert ar.format_place("renaissance / madinty") == "(رينيسانس) / madinty"

    assert en.reason_label("http_429") == "(VOX) rate-limited the request (429)"
    assert "(VOX)" in en.admin_upstream_down(
        "network", en.format_place("vox / mall-of-egypt"), "2026-11-04 12:00:00", 75
    )
    assert "(VOX)" in en.admin_upstream_recovered(5)
    assert en.format_place("vox / mall-of-egypt") == "(VOX) / mall-of-egypt"
    assert en.format_place("renaissance / madinty") == "(Renaissance) / madinty"


def test_admin_alert_does_not_cry_outage_before_the_breaker_opens():
    ar = i18n.for_language("ar")
    en = i18n.for_language("en")

    transient = ar.admin_upstream_down(
        "network", ar.format_place("vox / mall-of-egypt"), "2026-11-04 12:00:00", 60
    )
    assert "مشكلة مؤقتة" in transient
    assert "واقعة" not in transient
    assert "وقفت التنبيهات" not in transient
    assert "\n\n" in transient

    opened = ar.admin_upstream_down(
        "http2",
        ar.format_place("renaissance / madinty"),
        "2026-11-04 12:00:00",
        300,
        1,
        True,
        provider="renaissance",
    )
    assert "(رينيسانس) واقعة" in opened
    assert "وقفت التنبيهات" in opened
    assert "HTTP/2" in opened

    assert "Temporary problem" in en.admin_upstream_down(
        "network", en.format_place("vox / mall-of-egypt"), "2026-11-04 12:00:00", 60
    )
    assert "is down" in en.admin_upstream_down(
        "network",
        en.format_place("vox / mall-of-egypt"),
        "2026-11-04 12:00:00",
        300,
        1,
        True,
    )

    # Static screens describe the VOX-only product.
    assert "فوكس" in ar.onboard_intro("Zyad") and "رينيسانس" not in ar.onboard_intro("Zyad")
    assert "VOX" in en.onboard_intro("Zyad") and "Renaissance" not in en.onboard_intro("Zyad")


# --------------------------------------------------------------------- version


def test_version_is_semver():
    assert SEMVER.fullmatch(version.__version__)
    assert version.__version__ == version.VERSION
    assert version.RELEASE_NAME


def test_changelog_documents_the_current_version():
    changelog = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
    assert changelog.exists()
    assert f"## [{version.__version__}]" in changelog.read_text(encoding="utf-8")


def test_version_is_shown_to_users():
    i18n.set_language("en")
    try:
        assert version.__version__ in strings.version_line()
        assert version.__version__ in strings.settings_text(True, "en")
    finally:
        i18n.set_language("ar")
