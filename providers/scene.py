"""Scene Cinemas (Egypt) provider.

Scene runs two branch sites — Cairo Festival City and District 5 — on a
server-rendered Laravel app.  Each branch page exposes a date strip, and the
same URL with ``?business_day=DD-MM-YYYY&ajax=1`` returns every movie and
session for that day as one HTML fragment.  A single request therefore covers
a whole branch/day, which keeps scanning cheap.

The listing never exposes seat counts or a sold-out flag, so
``seats_available`` stays ``None`` and every listed session is ``AVAILABLE``.
The watch screen hides the seat mode for this cinema instead of promising an
alert that can never fire.

Sessions after midnight are grouped by Scene under the previous *business*
day.  They are moved to their real calendar date here, so a watch for 00:30
expires at the right time and the alert says "after midnight" correctly.  A
day is always read together with the day before it, because that is where its
after-midnight sessions live.

Booking and seat-map pages are never opened.
"""

from __future__ import annotations

import logging
import re
from dataclasses import replace
from datetime import date as date_cls
from datetime import timedelta
from typing import Any

from bs4 import BeautifulSoup

from cache import (
    Cache,
    branches_key,
    coming_soon_key,
    dates_key,
    movie_details_key,
    movies_key,
)
from config import Settings
from http_client import HttpClient, UpstreamError
from models import AVAILABLE, Branch, Movie, Showtime
from providers.base import CinemaProvider, UpstreamFormatError
from timeutil import today_iso

logger = logging.getLogger(__name__)

#: Scene gives every branch its own subdomain but the same app and markup.
BASE_URLS = {
    "cfc": "https://cfc.scenecinemas.com",
    "district5": "https://district5.scenecinemas.com",
}

BRANCH_PATHS = {
    "cfc": "/branches/scene-cairo-festival-city.html",
    "district5": "/branches/scene-district-5.html",
}

#: Stable ids and names.  The branch picker must still work during an outage.
_FALLBACK_BRANCHES = (
    Branch(
        "cfc",
        "Scene Cinema - Cairo Festival City",
        "scene",
        "https://cfc.scenecinemas.com/branches/scene-cairo-festival-city.html",
    ),
    Branch(
        "district5",
        "Scene Cinema - District 5",
        "scene",
        "https://district5.scenecinemas.com/branches/scene-district-5.html",
    ),
)

_TIME_RE = re.compile(r"(\d{1,2}):(\d{2})\s*(am|pm)?", re.IGNORECASE)
_DATE_RE = re.compile(r"LoadShowtimes\('(\d{2})-(\d{2})-(\d{4})'\)")
_SLUG_RE = re.compile(r"/movie-details/([^\"'?#]+)\.html")
_SHOWTIME_RE = re.compile(r"showtime-([a-f0-9]{24})")
_RUNTIME_RE = re.compile(r"Run Time:\s*(\d+)\s*HRS?\s*(?:(\d+)\s*MINS?)?", re.IGNORECASE)

#: Times before this hour belong to the previous business day's late show.
_MIDNIGHT_CUTOFF = "06:00"

#: How many advanced-booking titles to inspect for pre-sale dates.
_MAX_ADVANCED_MOVIES = 8


def normalize_time(raw: object) -> str | None:
    """Return ``HH:MM`` for ``10:30 AM`` / ``22:15``; ``None`` if unreadable."""

    match = _TIME_RE.search(str(raw or ""))
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    suffix = (match.group(3) or "").lower()
    if suffix == "pm" and hour < 12:
        hour += 12
    if suffix == "am" and hour == 12:
        hour = 0
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def to_iso(value: object) -> str | None:
    """``10-11-2026`` -> ``2026-11-10``."""

    text = str(value or "").strip()
    match = re.fullmatch(r"(\d{1,2})-(\d{1,2})-(\d{4})", text)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    try:
        return date_cls(year, month, day).isoformat()
    except ValueError:
        return None


def to_business_day(value: str) -> str:
    """``2026-11-10`` -> ``10-11-2026`` (the query Scene expects)."""

    parsed = date_cls.fromisoformat(value)
    return parsed.strftime("%d-%m-%Y")


def session_date(business_day: str, time_value: str) -> str:
    """Return the real calendar day a session starts on.

    A 00:30 show listed under Tuesday actually starts on Wednesday.  Keeping
    the business day would make the watch expire before it can fire.
    """

    if time_value < _MIDNIGHT_CUTOFF:
        try:
            return (
                date_cls.fromisoformat(business_day) + timedelta(days=1)
            ).isoformat()
        except (TypeError, ValueError):
            return business_day
    return business_day


def _clean(value: object) -> str:
    return " ".join(str(value or "").split())


def _title_key(value: object) -> str:
    return _clean(value).lower()


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", _clean(value).lower()).strip("-")
    return slug or _clean(value)


def parse_dates(html: str) -> list[str]:
    """Every business day in a branch or movie page date strip."""

    values = {
        iso
        for day in _DATE_RE.findall(html)
        if (iso := to_iso(f"{day[0]}-{day[1]}-{day[2]}"))
    }
    return sorted(values)


def parse_movie_links(html: str) -> dict[str, dict[str, Any]]:
    """Map a normalised title to its detail slug and booking state.

    The home page repeats each title in the carousel and the grid, and only
    the carousel says "Advanced Booking".  Merging by title keeps one entry
    per movie and remembers the wider date range when it appears.
    """

    soup = BeautifulSoup(html, "lxml")
    found: dict[str, dict[str, Any]] = {}
    for anchor in soup.select('a[href*="/movie-details/"]'):
        href = str(anchor.get("href") or "")
        match = _SLUG_RE.search(href)
        if not match:
            continue
        slug = match.group(1)
        text = _clean(anchor.get_text(" "))
        title = _clean(anchor.get("title") or "")
        if not title and text and text.lower() not in {"advanced booking", "book now", "showtimes"}:
            title = text
        if not title:
            continue
        key = _title_key(title)
        entry = found.setdefault(
            key, {"title": title, "slug": slug, "advanced": False}
        )
        entry["advanced"] = entry["advanced"] or "advanced booking" in text.lower()
    return found


def parse_day(html: str, business_day: str) -> list[dict[str, Any]]:
    """Parse one branch/day fragment into movie cards with their sessions."""

    lowered = html.lower()
    if "<!doctype" in lowered or "<html" in lowered:
        raise UpstreamFormatError("Scene AJAX returned a full page")
    if "film-cards-list" not in html:
        if not html.strip() or len(html) < 500:
            return []
        raise UpstreamFormatError("Scene day page has no movie list")

    soup = BeautifulSoup(html, "lxml")
    movies: list[dict[str, Any]] = []
    for card in soup.select("li.film-cards-list-item"):
        anchor = card.select_one('a[href^="javascript:_vueShowTickets"]')
        title = _clean(anchor.get("title") if anchor is not None else "")
        if not title and anchor is not None:
            match = re.search(
                r"_vueShowTickets\('\d+','([^']+)'", str(anchor.get("href") or "")
            )
            title = _clean(match.group(1)) if match else ""
        if not title:
            continue
        rating_node = card.select_one(".glxmovierate span")
        poster_node = card.select_one("img[data-src]")
        sessions: list[dict[str, Any]] = []
        for group in card.find_all("div", class_=re.compile(r"^ex_.*_content$")):
            label = group.find("span")
            hall = _clean(label.get_text(" ")) if label is not None else "Standard"
            for link in group.select("a[href*='showtime-']"):
                time_value = normalize_time(link.get_text(" "))
                href = str(link.get("href") or "")
                match = _SHOWTIME_RE.search(href)
                if not time_value or not match:
                    continue
                sessions.append(
                    {
                        "time": time_value,
                        "hall": hall or "Standard",
                        "booking_url": href,
                        "showtime_id": match.group(1),
                        "date": session_date(business_day, time_value),
                    }
                )
        if sessions:
            movies.append(
                {
                    "title": title,
                    "rating": _clean(rating_node.get_text(" "))
                    if rating_node is not None
                    else None,
                    "poster_url": str(poster_node.get("data-src") or "")
                    if poster_node is not None
                    else None,
                    "sessions": sessions,
                }
            )
    return movies


def parse_movie_page(html: str, fallback: Movie) -> tuple[Movie, list[str]]:
    """Read the facts Scene publishes on a movie's own page."""

    soup = BeautifulSoup(html, "lxml")
    name_node = soup.select_one("h1 .movie-name")
    if name_node is None:
        raise UpstreamFormatError("Scene movie page has no title")
    rating_node = soup.select_one("h1 .rating-movie")
    text = _clean(soup.get_text(" "))

    runtime_text = ""
    language = fallback.language
    for span in soup.select(".movie_basis span"):
        value = _clean(span.get_text(" "))
        lower = value.lower()
        if lower.startswith("run time:"):
            runtime_text = value
        elif lower.startswith("language:"):
            language = value.split(":", 1)[1].strip() or language

    duration = None
    runtime = _RUNTIME_RE.search(f"{runtime_text} {text}")
    if runtime:
        duration = int(runtime.group(1)) * 60 + int(runtime.group(2) or 0)
        if not duration:
            duration = None

    synopsis = None
    for paragraph in soup.find_all("p"):
        value = _clean(paragraph.get_text(" "))
        if value.lower().startswith("story:"):
            synopsis = value[len("story:") :].strip() or None
            break

    trailer_node = soup.select_one('a[href*="youtube.com/watch"]')
    trailer = str(trailer_node.get("href") or "") if trailer_node is not None else None

    details = replace(
        fallback,
        name=_clean(name_node.get_text(" ")) if name_node is not None else fallback.name,
        rating=_clean(rating_node.get_text(" ")) if rating_node is not None else fallback.rating,
        duration_minutes=duration or fallback.duration_minutes,
        language=language,
        synopsis=synopsis or fallback.synopsis,
        trailer_url=trailer or fallback.trailer_url,
    )
    return details, parse_dates(html)


class SceneProvider(CinemaProvider):
    name = "scene"
    showtimes_per_movie = False
    supports_seats = False
    seat_counts = False

    def __init__(
        self,
        http: HttpClient,
        cache: Cache,
        settings: Settings,
        posters: Any | None = None,
    ) -> None:
        self.http = http
        self.cache = cache
        self.settings = settings
        self.posters = posters

    # ------------------------------------------------------------------ public
    async def get_branches(self, force_refresh: bool = False) -> list[Branch]:
        key = branches_key(self.name)
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=self.settings.cache_static_ttl)
            if cached:
                return [Branch(**item) for item in cached]
        branches = list(_FALLBACK_BRANCHES)
        await self.cache.put_json(
            key, [branch.__dict__ for branch in branches], self.settings.cache_static_ttl
        )
        return branches

    async def get_dates(self, branch_id: str, force_refresh: bool = False) -> list[str]:
        key = dates_key(self.name, branch_id)
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=self.settings.cache_listings_ttl)
            if cached is not None:
                return list(cached)
        try:
            branch_dates = parse_dates(await self._branch_html(branch_id, force_refresh))
            upcoming = await self._upcoming(branch_id, force_refresh)
        except Exception:
            logger.exception("Could not read Scene dates for %s", branch_id)
            if force_refresh:
                raise
            stale = await self.cache.get_json(key, allow_stale=True)
            return list(stale) if stale else []

        dates = set(branch_dates)
        for entry in upcoming:
            dates.update(entry.get("dates") or ())
        today = today_iso(self.settings.timezone)
        keep_from = today
        values = sorted(day for day in dates if day >= keep_from)

        # A late-night show on the last day of a contiguous run actually
        # starts the next calendar day.  Check each run's tail (not just the
        # global maximum) and add the next day only when it has sessions.
        runs: list[list[str]] = []
        for day in values:
            current = date_cls.fromisoformat(day)
            if runs and (current - date_cls.fromisoformat(runs[-1][-1])).days == 1:
                runs[-1].append(day)
            else:
                runs.append([day])
        extra: list[str] = []
        for run in runs:
            try:
                tail = (date_cls.fromisoformat(run[-1]) + timedelta(days=1)).isoformat()
                if (await self._day_snapshot(branch_id, tail))[1]:
                    extra.append(tail)
            except Exception:
                logger.debug("Could not check the after-midnight day for %s", branch_id)
        if extra:
            values = sorted(set(values) | set(extra))

        await self.cache.put_json(key, values, self.settings.cache_listings_ttl)
        return values

    async def get_movies(
        self, branch_id: str, date: str, force_refresh: bool = False
    ) -> list[Movie]:
        key = movies_key(self.name, branch_id, date)
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=self.settings.cache_listings_ttl)
            if cached is not None:
                return [Movie(**item) for item in cached]
        try:
            movies, _ = await self._day_snapshot(
                branch_id, date, force_refresh=force_refresh
            )
        except Exception:
            logger.exception("Could not read Scene movies for %s %s", branch_id, date)
            if force_refresh:
                raise
            stale = await self.cache.get_json(key, allow_stale=True)
            return [Movie(**item) for item in stale] if stale else []
        await self.cache.put_json(
            key, [movie.__dict__ for movie in movies], self.settings.cache_listings_ttl
        )
        return movies

    async def get_showtimes(
        self,
        branch_id: str,
        date: str,
        movie_id: str | None = None,
        force_refresh: bool = False,
        ttl: float | None = None,
    ) -> list[Showtime]:
        _, showtimes = await self._day_snapshot(
            branch_id, date, force_refresh=force_refresh, ttl=ttl
        )
        if movie_id:
            wanted = _title_key(movie_id)
            showtimes = [
                item
                for item in showtimes
                if item.movie_id == movie_id or _title_key(item.movie_name) == wanted
            ]
        return showtimes

    async def get_day_showtimes(
        self, branch_id: str, date: str, force_refresh: bool = False
    ) -> list[Showtime]:
        _, showtimes = await self._day_snapshot(
            branch_id, date, force_refresh=force_refresh
        )
        return showtimes

    async def get_branch_movies(
        self, branch_id: str, force_refresh: bool = False
    ) -> list[Movie]:
        dates = await self.get_dates(branch_id, force_refresh=force_refresh)
        movies: dict[str, Movie] = {}
        if dates:
            for movie in await self.get_movies(
                branch_id, dates[0], force_refresh=force_refresh
            ):
                movies[movie.id] = movie
        try:
            links = await self._home_links(branch_id, force_refresh=force_refresh)
        except Exception:
            links = {}
        for entry in links.values():
            movie_id = str(entry.get("slug") or slugify(str(entry.get("title") or "")))
            movies.setdefault(
                movie_id,
                Movie(
                    id=movie_id,
                    name=str(entry.get("title") or movie_id),
                    slug=movie_id,
                    provider=self.name,
                ),
            )
        return sorted(movies.values(), key=lambda item: _title_key(item.name))

    async def get_coming_soon(self, force_refresh: bool = False) -> list[Movie]:
        key = coming_soon_key(self.name)
        ttl = self.settings.cache_coming_soon_ttl
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=ttl)
            if cached is not None:
                return [Movie(**item) for item in cached]
        found: dict[str, Movie] = {}
        today = today_iso(self.settings.timezone)
        for branch in _FALLBACK_BRANCHES:
            try:
                entries = await self._upcoming(branch.id, force_refresh=force_refresh)
            except Exception:
                logger.exception("Could not read Scene pre-sales for %s", branch.id)
                continue
            for entry in entries:
                title = str(entry.get("title") or "")
                first = str(entry.get("first_date") or "")
                if not title or not first or first < today:
                    continue
                key_name = _title_key(title)
                found.setdefault(
                    key_name,
                    Movie(
                        id=str(entry.get("slug") or slugify(title)),
                        name=title,
                        slug=str(entry.get("slug") or slugify(title)),
                        provider=self.name,
                        release_date=first,
                    ),
                )
        movies = sorted(found.values(), key=lambda item: item.release_date or "")
        await self.cache.put_json(key, [movie.__dict__ for movie in movies], ttl)
        return movies

    async def get_movie_details(
        self, movie: Movie, force_refresh: bool = False
    ) -> Movie:
        key = movie_details_key(self.name, movie.slug or movie.id)
        ttl = self.settings.cache_movie_details_ttl
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=ttl)
            if cached:
                merged = {**movie.__dict__}
                merged.update(
                    {name: value for name, value in cached.items() if value not in (None, "")}
                )
                return await self._official_poster(Movie(**merged))

        slug = movie.slug or movie.id
        details = movie
        branch_ids = ["cfc", "district5"]
        for candidate in ("cfc", "district5"):
            try:
                links = await self._home_links(candidate)
            except Exception:
                continue
            if any(entry.get("slug") == slug for entry in links.values()):
                branch_ids = [candidate]
                break
        for branch_id in branch_ids:
            try:
                html = await self._movie_html(branch_id, slug, force_refresh)
                details, _ = parse_movie_page(html, movie)
                break
            except Exception:
                continue
        if details is movie:
            if force_refresh:
                raise UpstreamError(
                    "Scene movie details unavailable", reason="parse", url=self._base("cfc")
                )
            return movie
        await self.cache.put_json(
            key,
            {
                "rating": details.rating,
                "duration_minutes": details.duration_minutes,
                "language": details.language,
                "synopsis": details.synopsis,
                "trailer_url": details.trailer_url,
            },
            ttl,
        )
        return await self._official_poster(details)

    async def get_movie_poster(self, movie: Movie) -> str | None:
        if self.posters is not None:
            try:
                poster = await self.posters.url(movie.name)
                if poster:
                    return poster
            except Exception:
                logger.debug("Scene poster lookup failed for %s", movie.name)
        return movie.poster_url

    async def _official_poster(self, movie: Movie) -> Movie:
        return replace(movie, poster_url=await self.get_movie_poster(movie))

    # ------------------------------------------------------------------ upstream
    def _base(self, branch_id: str) -> str:
        try:
            return BASE_URLS[branch_id]
        except KeyError as exc:
            raise UpstreamFormatError(f"Unknown Scene branch: {branch_id}") from exc

    async def _fetch(
        self,
        url: str,
        key: str,
        ttl: float,
        *,
        force_refresh: bool = False,
        target_key: str | None = None,
    ) -> str:
        result = await self.http.get(
            url,
            key,
            ttl,
            force_refresh=force_refresh,
            target_key=target_key,
            allow_stale=not force_refresh,
            headers={"Accept": "text/html"},
        )
        if not result.text:
            await self.http.report_failure("empty", target_key, url)
            raise UpstreamFormatError(f"Empty response from {url}")
        return result.text

    async def _branch_html(self, branch_id: str, force_refresh: bool = False) -> str:
        url = f"{self._base(branch_id)}{BRANCH_PATHS.get(branch_id, '')}"
        return await self._fetch(
            url,
            f"{self.name}:branch:{branch_id}",
            self.settings.cache_listings_ttl,
            force_refresh=force_refresh,
            target_key=f"{self.name}:{branch_id}",
        )

    async def _home_links(
        self, branch_id: str, force_refresh: bool = False
    ) -> dict[str, dict[str, Any]]:
        key = f"{self.name}:links:{branch_id}"
        ttl = self.settings.cache_listings_ttl
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=ttl)
            if cached is not None:
                return cached
        html = await self._fetch(
            f"{self._base(branch_id)}/home",
            f"{self.name}:home:{branch_id}",
            ttl,
            force_refresh=force_refresh,
            target_key=f"{self.name}:{branch_id}",
        )
        links = parse_movie_links(html)
        if not links:
            raise UpstreamFormatError("Scene home page has no movie links")
        await self.cache.put_json(key, links, ttl)
        return links

    async def _movie_html(
        self, branch_id: str, slug: str, force_refresh: bool = False
    ) -> str:
        return await self._fetch(
            f"{self._base(branch_id)}/movie-details/{slug}.html",
            f"{self.name}:movie:{branch_id}:{slug}",
            self.settings.cache_listings_ttl,
            force_refresh=force_refresh,
            target_key=f"{self.name}:{branch_id}",
        )

    async def _upcoming(
        self, branch_id: str, force_refresh: bool = False
    ) -> list[dict[str, Any]]:
        key = f"{self.name}:upcoming:{branch_id}"
        ttl = self.settings.cache_coming_soon_ttl
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=ttl)
            if cached is not None:
                return cached
        try:
            links = await self._home_links(branch_id, force_refresh=force_refresh)
        except Exception:
            links = {}
        entries: list[dict[str, Any]] = []
        advanced = [entry for entry in links.values() if entry.get("advanced")]
        for entry in advanced[:_MAX_ADVANCED_MOVIES]:
            slug = str(entry.get("slug") or "")
            title = str(entry.get("title") or "")
            if not slug or not title:
                continue
            try:
                html = await self._movie_html(branch_id, slug, force_refresh)
                _, dates = parse_movie_page(html, Movie(slug, title, slug, self.name))
            except Exception:
                logger.debug("Could not read Scene pre-sale dates for %s", title)
                continue
            if not dates:
                continue
            entries.append(
                {
                    "title": title,
                    "slug": slug,
                    "dates": dates,
                    "first_date": dates[0],
                }
            )
        entries.sort(key=lambda item: (item.get("first_date") or "", item["title"]))
        await self.cache.put_json(key, entries, ttl)
        return entries

    async def _day_html(
        self, branch_id: str, business_day: str, force_refresh: bool
    ) -> str:
        url = (
            f"{self._base(branch_id)}{BRANCH_PATHS[branch_id]}"
            f"?business_day={to_business_day(business_day)}&ajax=1"
        )
        return await self._fetch(
            url,
            f"{self.name}:day:{branch_id}:{business_day}",
            self.settings.cache_showtimes_ttl,
            force_refresh=force_refresh,
            target_key=f"{self.name}:{branch_id}",
        )

    async def _day_snapshot(
        self,
        branch_id: str,
        date: str,
        force_refresh: bool = False,
        ttl: float | None = None,
    ) -> tuple[list[Movie], list[Showtime]]:
        key = f"{self.name}:snapshot:{branch_id}:{date}"
        ttl = ttl or self.settings.cache_showtimes_ttl
        if not force_refresh:
            cached = await self.cache.get_json(key, ttl=ttl)
            if cached is not None:
                return (
                    [Movie(**item) for item in cached.get("movies", [])],
                    [Showtime.from_dict(item) for item in cached.get("showtimes", [])],
                )

        try:
            previous = (
                date_cls.fromisoformat(date) - timedelta(days=1)
            ).isoformat()
            pages = [
                (date, await self._day_html(branch_id, date, force_refresh)),
                (previous, await self._day_html(branch_id, previous, force_refresh)),
            ]
            links = await self._home_links(branch_id, force_refresh=force_refresh)
        except Exception:
            if force_refresh:
                raise
            stale = await self.cache.get_json(key, allow_stale=True)
            if stale:
                return (
                    [Movie(**item) for item in stale.get("movies", [])],
                    [Showtime.from_dict(item) for item in stale.get("showtimes", [])],
                )
            raise

        movies: dict[str, Movie] = {}
        showtimes: dict[str, Showtime] = {}
        for business_day, html in pages:
            for card in parse_day(html, business_day):
                title = str(card["title"])
                link = links.get(_title_key(title)) or {}
                movie_id = str(link.get("slug") or slugify(title))
                movie = movies.get(movie_id)
                if movie is None:
                    movie = Movie(
                        id=movie_id,
                        name=title,
                        slug=movie_id,
                        provider=self.name,
                        poster_url=card.get("poster_url") or None,
                        rating=card.get("rating") or None,
                    )
                    movies[movie_id] = movie
                for session in card["sessions"]:
                    if session["date"] != date:
                        continue
                    showtime = Showtime(
                        provider=self.name,
                        branch_id=branch_id,
                        date=date,
                        movie_id=movie_id,
                        movie_name=title,
                        time=session["time"],
                        hall_type=session["hall"],
                        status=AVAILABLE,
                        seats_available=None,
                        booking_url=session["booking_url"],
                        showtime_id=session["showtime_id"],
                    )
                    showtimes[showtime.showtime_id or showtime.key] = showtime

        ordered_movies = sorted(movies.values(), key=lambda item: _title_key(item.name))
        ordered_shows = sorted(
            showtimes.values(), key=lambda item: (item.movie_name, item.time, item.hall_type)
        )
        await self.cache.put_json(
            key,
            {
                "movies": [movie.__dict__ for movie in ordered_movies],
                "showtimes": [show.to_dict() for show in ordered_shows],
            },
            ttl,
        )
        return ordered_movies, ordered_shows
