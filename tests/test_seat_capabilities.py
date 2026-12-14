"""Seat capabilities are honest per cinema."""

from __future__ import annotations

import i18n
import strings
from keyboards import watch_detail_keyboard, watch_modes_keyboard
from providers.base import (
    provider_seat_data,
    provider_supports_seat_counts,
    provider_supports_seats,
)


def test_each_cinema_declares_the_seat_data_it_really_has():
    assert provider_seat_data("vox") == "returns"
    assert provider_supports_seats("vox") is True
    assert provider_supports_seat_counts("vox") is False

    assert provider_seat_data("renaissance") == "returns"
    assert provider_supports_seats("renaissance") is True
    assert provider_supports_seat_counts("renaissance") is False

    assert provider_seat_data("premiere") == "none"
    assert provider_supports_seats("premiere") is False
    assert provider_supports_seat_counts("premiere") is False

    assert provider_supports_seats("scene") is False


def test_vox_keeps_the_seat_mode_without_promising_a_count():
    i18n.set_language("ar")
    try:
        note = strings.seat_data_note("vox")
        assert "مش بتنشر عدد كراسي مباشر" in note

        text = strings.watch_modes(
            "Dune", "City Stars", "2026-11-10", "showtime", True, note
        )
        assert "لما كراسي تتاح أو ترجع" in text
        assert "عدد كراسي مباشر" in text
        assert "أو أكتر" not in text

        watch = {
            "id": 5,
            "alert_mode": "all",
            "scope": "showtime",
            "provider": "vox",
        }
        callbacks = [
            button.callback_data
            for row in watch_detail_keyboard(watch).inline_keyboard
            for button in row
        ]
        assert "w:seats:5" not in callbacks

        detail = strings.watch_detail(
            "City Stars",
            "2026-11-10",
            "Dune",
            "18:00",
            "MAX",
            "all",
            provider="vox",
        )
        assert "بنبّهك عند" not in detail
        assert "🪑" not in detail
    finally:
        i18n.set_language("ar")


def test_renaissance_keeps_the_seat_mode_without_a_threshold():
    i18n.set_language("ar")
    try:
        note = strings.seat_data_note("renaissance")
        assert "عدد الكراسي" in note

        text = strings.watch_modes(
            "Dune", "City Stars", "2026-11-10", "showtime", True, note
        )
        assert "لما كراسي تتاح أو ترجع" in text
        assert "عدد الكراسي" in text
        assert "أو أكتر" not in text
    finally:
        i18n.set_language("ar")


def test_premiere_has_no_seat_mode_and_explains_why():
    i18n.set_language("ar")
    try:
        note = strings.seat_data_note("premiere")
        assert "مش بتنشر بيانات كراسي" in note

        watch = {
            "id": 6,
            "alert_mode": "all",
            "scope": "showtime",
            "provider": "premiere",
        }
        callbacks = [
            button.callback_data
            for row in watch_modes_keyboard(watch, supports_seats=False).inline_keyboard
            for button in row
        ]
        assert "w:mode:6:seats" not in callbacks

        text = strings.watch_modes(
            "Dune", "Premiere Plaza", "2026-11-10", "showtime", False, note
        )
        assert "لما كراسي" not in text
        assert "مش بتنشر بيانات كراسي" in text
    finally:
        i18n.set_language("ar")
