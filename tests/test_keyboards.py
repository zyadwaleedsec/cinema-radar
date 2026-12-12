"""Keyboard builders must work with both cached dicts and model objects."""

from __future__ import annotations

from keyboards import (
    branch_keyboard,
    branches_filter_keyboard,
    main_menu_keyboard,
    movie_keyboard,
    search_keyboard,
    search_results_keyboard,
    seat_choice_keyboard,
    showtime_keyboard,
    watch_alert_keyboard,
    watch_created_keyboard,
    watch_detail_keyboard,
    watch_modes_keyboard,
    watches_keyboard,
)
from models import Branch, Movie, Showtime


def _texts(markup) -> list[str]:
    return [row[0].text for row in markup.inline_keyboard]


def _all_texts(markup) -> list[str]:
    return [button.text for row in markup.inline_keyboard for button in row]


def test_branch_keyboard_accepts_cached_dicts():
    branches = [{"id": "city-centre-almaza", "name": "سيتي سنتر الماظة"}]
    assert _texts(branch_keyboard(branches))[0] == "سيتي سنتر الماظة"


def test_branch_keyboard_accepts_models():
    branches = [Branch("mall-of-egypt", "مول مصر")]
    assert _texts(branch_keyboard(branches))[0] == "مول مصر"


def test_movie_keyboard_accepts_cached_dicts():
    movies = [{"id": "m1", "name": "فيلم تجريبي"}]
    assert _texts(movie_keyboard(movies))[0] == "فيلم تجريبي"


def test_movie_keyboard_accepts_models():
    movies = [Movie("m1", "فيلم تجريبي", "demo")]
    assert _texts(movie_keyboard(movies))[0] == "فيلم تجريبي"


def test_seat_choice_keyboard_offers_one_to_four_and_custom():
    keyboard = seat_choice_keyboard()
    callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert callbacks[:4] == ["add:seats:1", "add:seats:2", "add:seats:3", "add:seats:4"]
    assert "add:seats_custom" in callbacks


def test_watch_detail_keyboard_shows_and_edits_the_seat_count():
    keyboard = watch_detail_keyboard({"id": 7, "alert_mode": "all", "required_seats": 3})
    button = keyboard.inline_keyboard[1][0]
    assert button.callback_data == "w:seats:7"
    assert "3" in button.text


def test_new_day_watch_keyboard_hides_the_seat_editor():
    keyboard = watch_detail_keyboard(
        {"id": 7, "alert_mode": "new_date", "scope": "movie_all_dates", "required_seats": 3}
    )
    callbacks = [button.callback_data for row in keyboard.inline_keyboard for button in row]
    assert "w:seats:7" not in callbacks
    assert "w:modes:7" in callbacks
    modes = watch_modes_keyboard(
        {"id": 7, "alert_mode": "new_date", "scope": "movie_all_dates", "required_seats": 3}
    )
    mode_callbacks = [button.callback_data for row in modes.inline_keyboard for button in row]
    assert "w:mode:7:new_date" in mode_callbacks


def test_branches_filter_keyboard_marks_selected_dict():
    branches = [{"id": "a", "name": "فرع أ"}]
    assert _texts(branches_filter_keyboard(branches, ["vox:a"]))[0].startswith("✅")


def test_showtime_keyboard_accepts_dicts_and_models():
    as_dict = {
        "time": "18:00",
        "hall_type": "MAX",
        "status": "AVAILABLE",
        "seats_available": 3,
    }
    as_model = Showtime(
        provider="vox",
        branch_id="a",
        date="2026-11-02",
        movie_id="m1",
        movie_name="Film",
        time="18:00",
        hall_type="MAX",
        status="AVAILABLE",
        seats_available=3,
    )
    assert _texts(showtime_keyboard([as_dict]))[0] == _texts(showtime_keyboard([as_model]))[0]


def test_showtime_keyboard_offers_watching_the_whole_day():
    callbacks = {
        button.callback_data
        for row in showtime_keyboard(
            [{"time": "18:00", "hall_type": "MAX", "status": "AVAILABLE"}]
        ).inline_keyboard
        for button in row
    }
    assert "st:all" in callbacks


def test_watches_keyboard_labels_movie_scope_without_sentinel_time():
    rows = watches_keyboard(
        [
            {
                "id": 12,
                "date": "2026-12-16",
                "showtime": "*",
                "hall_type": "*",
                "movie_name": "Avengers",
                "scope": "movie",
            }
        ]
    )
    text = rows.inline_keyboard[0][0].text
    assert "كل الحفلات" in text
    assert "*" not in text


def test_movie_keyboard_offers_name_search():
    texts = _all_texts(movie_keyboard([{"id": "m1", "name": "فيلم"}]))
    assert any("دوّر بالاسم" in text for text in texts)


def test_search_results_keyboard_offers_again_and_all():
    texts = _all_texts(search_results_keyboard([{"id": "m1", "name": "فيلم"}]))
    assert any("بحث تاني" in text for text in texts)
    assert any("كل الأفلام" in text for text in texts)


def test_main_menu_has_help_entry():
    texts = _all_texts(main_menu_keyboard())
    assert any("المساعدة" in text for text in texts)
    callbacks = {
        button.callback_data
        for row in main_menu_keyboard().inline_keyboard
        for button in row
        if button.callback_data
    }
    assert "menu:search" not in callbacks
    assert "menu:help" in callbacks


def test_search_prompt_keyboard_can_skip_to_all_movies():
    texts = _all_texts(search_keyboard())
    assert any("كل الأفلام" in text for text in texts)


def test_alert_has_booking_snooze_and_remove_buttons():
    markup = watch_alert_keyboard(5, "https://example/booking/5")
    buttons = [button for row in markup.inline_keyboard for button in row]
    assert any(button.url == "https://example/booking/5" for button in buttons)
    callbacks = {button.callback_data for button in buttons}
    assert "wa:snz:5" in callbacks
    assert "wa:del:5" in callbacks


def test_alert_can_carry_one_link_per_showtime_plus_the_day_page():
    markup = watch_alert_keyboard(
        5,
        "https://example/day",
        sessions=[
            ("MAX · 6:00 م", "https://example/booking/1"),
            ("MAX · 9:30 م", "https://example/booking/2"),
            ("GOLD · 11:15 م", "https://example/booking/3"),
            ("Standard · 2:00 م", "https://example/booking/4"),
        ],
    )
    rows = markup.inline_keyboard
    urls = [button.url for row in rows for button in row if button.url]

    assert urls == [
        "https://example/booking/1",
        "https://example/booking/2",
        "https://example/booking/3",
        "https://example/booking/4",
        "https://example/day",
    ]
    # Two per row keeps the list thumb-friendly instead of one tall column.
    assert len([button for button in rows[0] if button.url]) == 2


def test_trailer_button_opens_a_plain_youtube_watch_url():
    markup = watch_alert_keyboard(
        5, "https://example/booking/5", trailer_url="https://www.youtube.com/embed/dQw4w9WgXcQ"
    )
    buttons = [button for row in markup.inline_keyboard for button in row]
    trailer = next(button for button in buttons if button.url and "youtube" in button.url)
    assert trailer.url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_alert_omits_booking_button_without_url():
    callbacks = {
        button.callback_data
        for row in watch_alert_keyboard(5, None).inline_keyboard
        for button in row
    }
    assert callbacks == {"wa:snz:5", "wa:del:5"}


def test_watch_detail_keyboard_marks_mode_and_snooze():
    watch = {"id": 7, "alert_mode": "seats", "snoozed_until": None}
    buttons = [button for row in watch_detail_keyboard(watch).inline_keyboard for button in row]
    callbacks = {button.callback_data for button in buttons}
    assert "w:modes:7" in callbacks
    assert "w:snz:7" in callbacks
    assert "w:del:7" in callbacks
    mode_buttons = [button for row in watch_modes_keyboard(watch).inline_keyboard for button in row]
    mode_callbacks = {button.callback_data for button in mode_buttons}
    assert {
        "w:mode:7:seats",
        "w:mode:7:showtimes",
        "w:mode:7:opening",
        "w:mode:7:all",
    } <= mode_callbacks
    assert any(button.text.startswith("✅") and "كراسي" in button.text for button in mode_buttons)


def test_watch_detail_offers_unsnooze_when_snoozed():
    watch = {"id": 7, "alert_mode": "all", "snoozed_until": "2026-01-01T10:00:00+00:00"}
    callbacks = {
        button.callback_data
        for row in watch_detail_keyboard(watch).inline_keyboard
        for button in row
    }
    assert "w:snz0:7" in callbacks
    assert "w:snz:7" not in callbacks


def test_watches_list_opens_settings():
    rows = watches_keyboard(
        [
            {
                "id": 11,
                "date": "2026-12-16",
                "showtime": "10:45",
                "movie_name": "Avengers",
            }
        ]
    )
    callbacks = {button.callback_data for row in rows.inline_keyboard for button in row}
    assert "w:cfg:11" in callbacks


def test_created_watch_offers_settings_button():
    callbacks = {
        button.callback_data for row in watch_created_keyboard(9).inline_keyboard for button in row
    }
    assert "w:cfg:9" in callbacks
