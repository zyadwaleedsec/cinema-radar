"""Public cinema and movie pages used by alert links.

The URLs are built locally from data we already have.  Nothing here is fetched:
booking pages stay out of the bot entirely, and a link button only opens the
cinema's own public page in the user's browser.
"""

from __future__ import annotations

import re
from datetime import date as date_cls
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from models import Branch, Movie

#: Public movie page per provider.  ``{slug}`` is the identifier the provider
#: itself uses in its page URL, which is exactly what ``Movie.slug`` holds.
_MOVIE_PAGES = {
    "vox": "https://egy.voxcinemas.com/movies/{slug}",
    "renaissance": "https://rnscinemas.com/{lang}/movie/{slug}",
    "premiere": "https://www.premiere-cinemas.com/{lang}/movie-details/{slug}",
}

#: Scene runs two branch sites, so the movie page host depends on the branch.
_SCENE_HOSTS = {
    "cfc": "https://cfc.scenecinemas.com",
    "district5": "https://district5.scenecinemas.com",
}
_SCENE_BRANCH_PAGES = {
    "cfc": "/branches/scene-cairo-festival-city.html",
    "district5": "/branches/scene-district-5.html",
}
_SCENE_MOVIE = "{host}/movie-details/{slug}.html"

#: Fallback when a branch has no scraped page URL of its own.
_CINEMA_PAGES = {
    "premiere": "https://www.premiere-cinemas.com/{lang}/now-showing",
}

#: Sites that publish both languages under ``/<lang>/``.  A stored URL is
#: rewritten so an Arabic reader does not land on the English page.
_LOCALIZABLE_HOSTS = {"rnscinemas.com", "www.rnscinemas.com"}


def _site_language(lang: object) -> str:
    return "ar" if str(lang or "").strip().lower().startswith("ar") else "en"


def _localize_url(url: str, lang: str) -> str:
    parts = urlsplit(url)
    if (parts.hostname or "").lower() not in _LOCALIZABLE_HOSTS:
        return url
    segments = parts.path.split("/")
    if len(segments) > 1 and segments[1] in {"ar", "en"}:
        segments[1] = _site_language(lang)
        return urlunsplit(
            (parts.scheme, parts.netloc, "/".join(segments), parts.query, parts.fragment)
        )
    return url


def movie_page_url(
    movie: Movie, lang: str = "en", branch_id: str | None = None
) -> str | None:
    """Public movie page, or ``None`` when the provider has no known pattern."""

    slug = (movie.slug or movie.id or "").strip()
    if not slug:
        return None
    if movie.provider == "scene":
        host = _SCENE_HOSTS.get(str(branch_id or "").strip().lower(), _SCENE_HOSTS["cfc"])
        return _SCENE_MOVIE.format(host=host, slug=quote(slug, safe=".-_~"))
    template = _MOVIE_PAGES.get(movie.provider)
    if not template:
        return None
    return template.format(
        slug=quote(slug, safe=".-_~"),
        lang=_site_language(lang),
    )


def branch_showtimes_url(
    branch: Branch, date: str | None, lang: str = "en"
) -> str | None:
    """The branch's own showtimes page for one day.

    "See all showtimes" must never leave the cinema the card is about.  A
    movie page is provider-scoped, so a stale or mismatched movie provider can
    send the reader to another cinema's site; the branch's day page cannot.
    """

    if not date or date == "*":
        return None
    branch_id = quote(str(branch.id or "").strip(), safe="")
    if not branch_id:
        return None
    try:
        day = date_cls.fromisoformat(str(date))
    except (TypeError, ValueError):
        return None
    if branch.provider == "vox":
        return f"https://egy.voxcinemas.com/showtimes?c={branch_id}&d={day:%Y%m%d}"
    if branch.provider == "renaissance":
        return (
            f"https://rnscinemas.com/{_site_language(lang)}/cinemas/"
            f"{branch_id}/{day:%d-%m-%Y}"
        )
    return None


def cinema_page_url(branch: Branch, lang: str = "en") -> str | None:
    """The branch's own public page, with a provider listing as fallback."""

    if branch.url:
        return _localize_url(branch.url, lang)
    if branch.provider == "scene":
        host = _SCENE_HOSTS.get(str(branch.id or "").strip().lower())
        path = _SCENE_BRANCH_PAGES.get(str(branch.id or "").strip().lower())
        if host and path:
            return f"{host}{path}"
    template = _CINEMA_PAGES.get(branch.provider)
    if not template:
        return None
    return template.format(lang=_site_language(lang))


def watch_movie_url(watch: dict[str, Any], lang: str = "en") -> str | None:
    """Public movie page for a stored watch row.

    The watch stores the provider's movie id, which doubles as the page slug
    for every provider we support.  Opening the movie page lets the reader pick
    a showtime themselves when an alert covers several of them.
    """

    provider = str(watch.get("provider") or "").strip()
    slug = str(watch.get("movie_id") or "").strip()
    if not provider or not slug:
        return None
    movie = Movie(
        id=slug,
        name=str(watch.get("movie_name") or ""),
        slug=slug,
        provider=provider,
    )
    return movie_page_url(
        movie, lang, branch_id=str(watch.get("branch_id") or "") or None
    )


def watch_cinema_url(watch: dict[str, Any], lang: str = "en") -> str | None:
    """The watch's branch page, used when no movie page pattern exists."""

    provider = str(watch.get("provider") or "").strip()
    branch_id = str(watch.get("branch_id") or "").strip()
    if not provider or not branch_id:
        return None
    branch = Branch(
        id=branch_id,
        name=str(watch.get("branch_name") or ""),
        provider=provider,
    )
    return cinema_page_url(branch, lang)


_YOUTUBE_ID = re.compile(
    r"(?:youtube\.com/(?:embed/|shorts/|watch\?(?:.*&)?v=)|youtu\.be/)([A-Za-z0-9_-]{6,})"
)


def youtube_watch_url(url: str | None) -> str | None:
    """Normalise a trailer link to a plain YouTube watch URL.

    Providers store embeds, shorts or `youtu.be` links in different shapes;
    one canonical ``watch?v=`` URL lets the phone hand the tap straight to the
    YouTube app instead of the web player.
    """

    if not url:
        return None
    match = _YOUTUBE_ID.search(url)
    if match:
        return f"https://www.youtube.com/watch?v={match.group(1)}"
    return url
