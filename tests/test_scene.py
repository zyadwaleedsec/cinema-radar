"""Scene Cinemas parsing and provider behaviour."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import i18n
import strings
from http_client import FetchResult
from keyboards import watch_detail_keyboard, watch_modes_keyboard
from models import Movie
from providers.base import PROVIDER_DISPLAY, provider_supports_seats
from providers.scene import (
    SceneProvider,
    normalize_time,
    parse_dates,
    parse_day,
    parse_movie_links,
    parse_movie_page,
    session_date,
    to_iso,
)

HOME = """
<html><body>
<a href="https://cfc.scenecinemas.com/movie-details/dune-part-three.html"
   title="Dune: Part Three">Advanced Booking</a>
<a href="https://cfc.scenecinemas.com/movie-details/hadoota-arabic.html"
   title="Hadoota">Book Now</a>
<a href="https://cfc.scenecinemas.com/movie-details/hadoota-arabic.html"
   title="Hadoota"><img data-src="poster.jpg"></a>
</body></html>
"""

BRANCH = """
<html><body>
<a href="javascript:LoadShowtimes('10-11-2026')"><li id="data-10-11-2026"></li></a>
<a href="javascript:LoadShowtimes('11-11-2026')"><li id="data-11-11-2026"></li></a>
</body></html>
"""

DAY_09 = """
<ul class="film-cards-list">
  <li class="film-cards-list-item active">
    <a href="javascript:_vueShowTickets('0','Hadoota','09-11-2026');" title="Hadoota">
      <span class="glxmovierate"><span class="sp1">PG</span></span>
      <img data-src="https://statics.scenecinemas.com/posters/hadoota.jpg">
    </a>
    <div class="program_showtimes_data" id="program_0">
      <div class="ex_stand_content">
        <span class="ex_stand">Standard</span>
        <ul>
          <li><a href="https://cfc.scenecinemas.com/showtime-cccccccccccccccccccccccc">12:30 AM</a></li>
        </ul>
      </div>
    </div>
  </li>
</ul>
"""

DAY_10 = """
<ul class="film-cards-list">
  <li class="film-cards-list-item active">
    <a href="javascript:_vueShowTickets('0','Hadoota','10-11-2026');" title="Hadoota">
      <span class="glxmovierate"><span class="sp1">PG</span></span>
      <img data-src="https://statics.scenecinemas.com/posters/hadoota.jpg">
    </a>
    <div class="program_showtimes_data" id="program_0">
      <div class="ex_stand_content mt-2">
        <span class="ex_stand">Standard</span>
        <ul>
          <li><a href="https://cfc.scenecinemas.com/showtime-aaaaaaaaaaaaaaaaaaaaaaaa">10:30 AM</a></li>
          <li><a href="https://cfc.scenecinemas.com/showtime-bbbbbbbbbbbbbbbbbbbbbbbb">12:30 AM</a></li>
        </ul>
      </div>
    </div>
  </li>
  <li class="film-cards-list-item active">
    <a href="javascript:_vueShowTickets('1','Dune: Part Three','10-11-2026');"
       title="Dune: Part Three">
      <span class="glxmovierate"><span class="sp3">12+</span></span>
      <img data-src="https://statics.scenecinemas.com/posters/dune.jpg">
    </a>
    <div class="program_showtimes_data" id="program_1">
      <div class="ex_imax_content mt-2">
        <span class="ex_imax">IMAX</span>
        <ul>
          <li><a href="https://cfc.scenecinemas.com/showtime-dddddddddddddddddddddddd">07:00 PM</a></li>
        </ul>
      </div>
    </div>
  </li>
</ul>
"""

DAY_11 = """
<ul class="film-cards-list">
  <li class="film-cards-list-item active">
    <a href="javascript:_vueShowTickets('0','Ebenezer','11-11-2026');" title="Ebenezer">
      <span class="glxmovierate"><span class="sp4">16+</span></span>
      <img data-src="https://statics.scenecinemas.com/posters/ebenezer.jpg">
    </a>
    <div class="program_showtimes_data" id="program_0">
      <div class="ex_stand_content">
        <span class="ex_stand">Standard</span>
        <ul>
          <li><a href="https://cfc.scenecinemas.com/showtime-eeeeeeeeeeeeeeeeeeeeeeee">12:30 AM</a></li>
        </ul>
      </div>
    </div>
  </li>
</ul>
"""

EMPTY_DAY = '<ul class="film-cards-list"></ul>'

MOVIE = """
<html><body>
<h1><span class="rating-movie">18+</span>
    <span class="movie-name">Dune: Part Three</span></h1>
<h2>Action | Sci-Fi</h2>
<div class="movie_basis">
  <span><i></i> Run Time: 2 HRS 35 MINS</span>
  <span><i></i> Language: English</span>
</div>
<p><span>Story: </span> Paul faces the fallout of his rise.</p>
<p class="trailer"><a href="https://www.youtube.com/watch?v=abc?autoplay=1">Play</a></p>
<a href="javascript:LoadShowtimes('16-12-2026')"></a>
<a href="javascript:LoadShowtimes('17-12-2026')"></a>
</body></html>
"""


class FakeHttp:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.failures: list[tuple] = []

    async def get(
        self,
        url,
        key,
        ttl,
        force_refresh=False,
        conditional=True,
        target_key=None,
        allow_stale=True,
        headers=None,
    ):
        self.calls.append(url)
        parsed = urlparse(url)
        if parsed.path.endswith("/home"):
            text = HOME
        elif "business_day=" in url:
            day = parse_qs(parsed.query)["business_day"][0]
            text = {
                "09-11-2026": DAY_09,
                "10-11-2026": DAY_10,
                "11-11-2026": DAY_11,
            }.get(day, EMPTY_DAY)
        elif parsed.path.startswith("/branches/"):
            text = BRANCH
        elif parsed.path.endswith("dune-part-three.html"):
            text = MOVIE
        else:
            text = "<html><body><h1><span class='movie-name'>Other</span></h1></body></html>"
        return FetchResult(text=text, status_code=200)

    async def report_failure(self, reason, target_key=None, url=None):
        self.failures.append((reason, target_key, url))


def test_date_time_and_slug_helpers():
    assert to_iso("10-11-2026") == "2026-11-10"
    assert to_iso("bad") is None
    assert normalize_time("10:30 AM") == "10:30"
    assert normalize_time("12:30 AM") == "00:30"
    assert normalize_time("nonsense") is None
    assert session_date("2026-11-10", "00:30") == "2026-11-11"
    assert session_date("2026-11-10", "18:00") == "2026-11-10"


def test_parse_dates_reads_the_branch_strip():
    assert parse_dates(BRANCH) == ["2026-11-10", "2026-11-11"]


def test_parse_movie_links_merges_duplicates_and_marks_advanced_booking():
    links = parse_movie_links(HOME)
    assert links["dune: part three"]["slug"] == "dune-part-three"
    assert links["dune: part three"]["advanced"] is True
    assert links["hadoota"]["advanced"] is False


def test_parse_day_reads_every_hall_and_moves_after_midnight():
    cards = {card["title"]: card for card in parse_day(DAY_10, "2026-11-10")}

    hadoota = cards["Hadoota"]
    assert [session["time"] for session in hadoota["sessions"]] == ["10:30", "00:30"]
    assert hadoota["sessions"][0]["hall"] == "Standard"
    assert hadoota["sessions"][0]["date"] == "2026-11-10"
    assert hadoota["sessions"][1]["date"] == "2026-11-11"
    assert hadoota["sessions"][0]["showtime_id"] == "a" * 24

    dune = cards["Dune: Part Three"]
    assert dune["sessions"][0]["hall"] == "IMAX"
    assert dune["rating"] == "12+"


def test_parse_movie_page_reads_facts_and_pre_sale_dates():
    details, dates = parse_movie_page(
        MOVIE, Movie("dune-part-three", "Dune", "dune-part-three", "scene")
    )

    assert details.name == "Dune: Part Three"
    assert details.rating == "18+"
    assert details.duration_minutes == 155
    assert details.language == "English"
    assert details.synopsis == "Paul faces the fallout of his rise."
    assert details.trailer_url == "https://www.youtube.com/watch?v=abc?autoplay=1"
    assert dates == ["2026-12-16", "2026-12-17"]


async def _provider(cache, test_settings):
    return SceneProvider(FakeHttp(), cache, test_settings)


async def test_get_dates_adds_pre_sales_and_the_after_midnight_day(
    cache, test_settings, monkeypatch
):
    provider = await _provider(cache, test_settings)
    # The fixture pages are dated; pin "today" so the test does not rot.
    monkeypatch.setattr(
        "providers.scene.today_iso", lambda tz=None: "2026-11-10", raising=False
    )

    dates = await provider.get_dates("cfc")

    assert "2026-11-10" in dates
    assert "2026-11-11" in dates
    # 12:30 AM on the 11th is really the 12th.
    assert "2026-11-12" in dates
    # Dune's own page carries the December pre-sale window.
    assert "2026-12-16" in dates
    assert "2026-12-17" in dates


async def test_showtimes_merge_the_previous_business_day(cache, test_settings):
    provider = await _provider(cache, test_settings)

    shows = await provider.get_showtimes("cfc", "2026-11-11")

    assert [(show.time, show.date) for show in shows] == [("00:30", "2026-11-11")]
    # The 00:30 show listed on the 10th belongs to the 11th, and the 10th's
    # 10:30 AM show does not leak into it.
    assert all(show.hall_type == "Standard" for show in shows)


async def test_movies_and_links_resolve_to_stable_slugs(cache, test_settings):
    provider = await _provider(cache, test_settings)

    movies = await provider.get_movies("cfc", "2026-11-10")

    by_name = {movie.name: movie for movie in movies}
    assert by_name["Dune: Part Three"].id == "dune-part-three"
    assert by_name["Hadoota"].id == "hadoota-arabic"


def test_scene_movie_and_branch_links_stay_on_the_right_subdomain():
    from links import cinema_page_url, movie_page_url
    from models import Branch

    movie = Movie("dune-part-three", "Dune", "dune-part-three", "scene")
    assert (
        movie_page_url(movie, branch_id="cfc")
        == "https://cfc.scenecinemas.com/movie-details/dune-part-three.html"
    )
    assert (
        movie_page_url(movie, branch_id="district5")
        == "https://district5.scenecinemas.com/movie-details/dune-part-three.html"
    )
    branch = Branch(
        "district5",
        "District 5",
        "scene",
        "https://district5.scenecinemas.com/branches/scene-district-5.html",
    )
    assert cinema_page_url(branch) == branch.url
    assert (
        cinema_page_url(Branch("cfc", "CFC", "scene"))
        == "https://cfc.scenecinemas.com/branches/scene-cairo-festival-city.html"
    )


def test_scene_opening_mode_fires_on_a_new_session():
    from watcher import MODE_OPENING, NEW_SHOWTIMES, alert_allowed

    assert alert_allowed(MODE_OPENING, NEW_SHOWTIMES, "scene") is True
    assert alert_allowed(MODE_OPENING, NEW_SHOWTIMES, "vox") is False


async def test_scene_opening_alert_uses_the_booking_copy(test_settings):
    from models import AVAILABLE, Showtime, WatchEvent
    from notifier import Notifier

    i18n.set_language("ar")
    try:
        showtime = Showtime(
            provider="scene",
            branch_id="cfc",
            date="2026-11-14",
            movie_id="dune-part-three",
            movie_name="Dune: Part Three",
            time="18:00",
            hall_type="IMAX",
            status=AVAILABLE,
            booking_url="https://cfc.scenecinemas.com/showtime-" + "a" * 24,
        )
        event = WatchEvent(
            kind="NEW_SHOWTIMES",
            showtime=showtime,
            times=("18:00", "21:30"),
        )
        watch = {
            "id": 7,
            "telegram_id": 12345,
            "provider": "scene",
            "branch_id": "cfc",
            "branch_name": "Scene Cinema - Cairo Festival City",
            "movie_id": "dune-part-three",
            "movie_name": "Dune: Part Three",
            "scope": "movie",
            "alert_mode": "opening",
            "date": "2026-11-14",
            "showtime": "18:00",
            "hall_type": "IMAX",
        }
        text, _ = Notifier(None, None, test_settings)._watch_alert_payload(watch, event)
        assert "الحجز فتح" in text
        assert "حفلات جديدة" not in text
    finally:
        i18n.set_language("ar")


def test_scene_hides_the_seat_mode():
    assert PROVIDER_DISPLAY["scene"] == "Scene"
    assert provider_supports_seats("scene") is False
    assert provider_supports_seats("vox") is True

    i18n.set_language("ar")
    try:
        assert "كراسي" not in strings.watch_modes(
            "Dune", "CFC", "2026-11-10", "showtime", supports_seats=False
        )
        watch = {"id": 1, "alert_mode": "all", "scope": "showtime", "provider": "scene"}
        callbacks = [
            button.callback_data
            for row in watch_modes_keyboard(watch, supports_seats=False).inline_keyboard
            for button in row
        ]
        assert "w:mode:1:seats" not in callbacks
        detail_callbacks = [
            button.callback_data
            for row in watch_detail_keyboard(watch, supports_seats=False).inline_keyboard
            for button in row
        ]
        assert "w:seats:1" not in detail_callbacks
    finally:
        i18n.set_language("ar")
