"""Per-user sliding-window rate limiter for messages and callbacks."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

import consent
import deeplinks
import freshness
import i18n
import strings
from config import Settings
from db import Database
from keyboards import consent_keyboard, language_keyboard


class RateLimitMiddleware(BaseMiddleware):
    """Max N bot actions per user per minute, with a polite refusal."""

    def __init__(self, settings: Settings, clock: Callable[[], float] | None = None) -> None:
        self.settings = settings
        self._clock = clock or time.monotonic
        self._hits: dict[int, deque[float]] = defaultdict(deque)
        self._last_sweep = self._clock()

    def _sweep(self, now: float) -> None:
        """Drop buckets that have been idle for more than one window."""

        if now - self._last_sweep < 300:
            return
        self._last_sweep = now
        stale = [
            user_id for user_id, bucket in self._hits.items() if not bucket or now - bucket[-1] > 60
        ]
        for user_id in stale:
            self._hits.pop(user_id, None)

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)
        now = self._clock()
        self._sweep(now)
        bucket = self._hits[user.id]
        while bucket and now - bucket[0] > 60:
            bucket.popleft()
        if len(bucket) >= self.settings.user_rate_limit_per_minute:
            text = strings.rate_limited()
            try:
                if isinstance(event, CallbackQuery):
                    await event.answer(text, show_alert=True)
                elif isinstance(event, Message):
                    await event.answer(text)
            except Exception:
                pass
            return None
        bucket.append(now)
        return await handler(event, data)


class LanguageMiddleware(BaseMiddleware):
    """Load the user's language and block the app until they choose one.

    Runs before the rate limiter so even the "slow down" message is localized.
    A user with ``users.lang IS NULL`` (everyone on first run, including people
    who onboarded before English existed) only sees the bilingual picker until
    they tap a language.  The operator sees the same picker on ``/start``; only
    the hidden admin commands and donation decisions stay available before the
    choice, defaulting to Arabic.
    """

    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None:
            return await handler(event, data)

        # Anything the handler has to read from cache is recorded here, so the
        # screen can say which cinema's data is old instead of staying silent.
        freshness.begin()

        # Never create a row here: the user only gets persisted after tapping
        # "I agree" on the consent screen.  Until then the chosen language lives
        # in memory (``consent.pending_language``).
        row = await self.db.get_user(user.id)
        is_admin = bool(self.settings.admin_id) and user.id == self.settings.admin_id
        lang = (row.get("lang") if row else None) or consent.pending_language(user.id)
        if not lang and _is_language_choice(event):
            lang = _language_from_callback(event)

        if not lang and is_admin and _is_admin_surface(event):
            lang = i18n.DEFAULT_LANGUAGE

        if not lang and not _is_language_choice(event):
            if isinstance(event, Message):
                _remember_deeplink(event)
            # The gate runs before the rate limiter, so a language-less account
            # could otherwise make the bot answer every message with a picker.
            now = time.monotonic()
            if not _picker_recent(user.id, now):
                await _show_language_picker(event, getattr(user, "language_code", None))
                _mark_picker(user.id, now)
            return None

        # The picker callback runs in the new language; its handler sets the
        # catalog before answering.
        if lang:
            i18n.set_language(lang)
        data["lang"] = i18n.get_language()
        data["user_row"] = row

        if not consent.has_consent(row) and not _is_consent_surface(event):
            await _show_consent(event)
            return None
        return await handler(event, data)


def _is_language_choice(event: TelegramObject) -> bool:
    return isinstance(event, CallbackQuery) and (event.data or "").startswith("lang:set:")


def _language_from_callback(event: TelegramObject) -> str | None:
    if not isinstance(event, CallbackQuery):
        return None
    parts = (event.data or "").split(":")
    return i18n.normalize(parts[2]) if len(parts) > 2 else None


def _is_consent_surface(event: TelegramObject) -> bool:
    """Surfaces allowed while consent is still missing."""

    if isinstance(event, CallbackQuery):
        return (event.data or "").startswith("consent:") or _is_language_choice(event)
    if isinstance(event, Message):
        head = (event.text or "").strip().split(maxsplit=1)[0].split("@", 1)[0].lower()
        return head in {"/privacy", "/language"}
    return False


#: At most one picker every 30 seconds per language-less account.  Without it
#: the gate (which runs before the rate limiter) would answer every message.
_PICKER_COOLDOWN_SECONDS = 30.0
_PICKER_MEMORY = 5000
_picker_sent: dict[int, float] = {}


def _picker_recent(user_id: int, now: float) -> bool:
    last = _picker_sent.get(user_id)
    return last is not None and now - last < _PICKER_COOLDOWN_SECONDS


def _mark_picker(user_id: int, now: float) -> None:
    if len(_picker_sent) >= _PICKER_MEMORY:
        cutoff = now - _PICKER_COOLDOWN_SECONDS
        for key in [key for key, sent in _picker_sent.items() if sent < cutoff]:
            _picker_sent.pop(key, None)
        if len(_picker_sent) >= _PICKER_MEMORY:
            _picker_sent.clear()
    _picker_sent[user_id] = now


# Surfaces that must keep working for the operator before a language is stored.
# ``/start`` deliberately stays out so the admin sees the same first-run flow
# as everyone else.
_ADMIN_COMMANDS = {"/admin", "/status", "/grant", "/revoke", "/imax"}


def _is_admin_surface(event: TelegramObject) -> bool:
    if isinstance(event, Message):
        head = (event.text or "").strip().split(maxsplit=1)[0].split("@", 1)[0].lower()
        return head in _ADMIN_COMMANDS
    if isinstance(event, CallbackQuery):
        return (event.data or "").startswith("dn:")
    return False


def _remember_deeplink(message: Message) -> None:
    text = (message.text or "").strip()
    if not text.startswith("/start"):
        return
    parts = text.split(maxsplit=1)
    if len(parts) > 1:
        deeplinks.remember(message.from_user.id, parts[1])


async def _show_consent(event: TelegramObject) -> None:
    text = strings.consent_text()
    keyboard = consent_keyboard()
    if isinstance(event, CallbackQuery):
        from handlers.utils import answer

        await answer(event)
        if event.message is not None:
            try:
                await event.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
            except Exception:
                await event.message.answer(text, reply_markup=keyboard, parse_mode="HTML")
        return
    if isinstance(event, Message):
        await event.answer(text, reply_markup=keyboard, parse_mode="HTML")


async def _show_language_picker(event: TelegramObject, language_code: str | None = None) -> None:
    # Lead with the language of their Telegram app when we can guess it.
    catalog = i18n.for_language(language_code or i18n.DEFAULT_LANGUAGE)
    text = catalog.language_screen()
    keyboard = language_keyboard()
    if isinstance(event, CallbackQuery):
        from handlers.utils import answer

        await answer(event)
        if event.message is not None:
            try:
                await event.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
            except Exception:
                await event.message.answer(text, reply_markup=keyboard, parse_mode="HTML")
        return
    if isinstance(event, Message):
        await event.answer(text, reply_markup=keyboard, parse_mode="HTML")
