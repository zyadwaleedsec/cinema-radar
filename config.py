"""Central configuration for Cinema Radar.

Every tunable interval, limit and secret lives here.  Secrets are read from the
environment (see ``.env.example``) and are never hard-coded in the source.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

from version import __version__

load_dotenv()

#: Public contact address used wherever an upstream service asks who we are.
BOT_CONTACT_EMAIL = "zyad.waleed.sec@gmail.com"
BOT_NAME = "CinemaRadarBot"
BOT_PRODUCT = "CinemaRadar"

#: Cinema sites sit behind a WAF that resets the HTTP/2 stream (curl error 92)
#: when the User-Agent contains an email address, a URL or the word "bot".  A
#: browser-shaped UA that still names the project is therefore used for cinema
#: requests; the contact address travels in the standard ``From`` header (see
#: ``HttpClient``).  APIs such as TMDB accept the fully identified UA below.
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    f"(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 {BOT_PRODUCT}/{__version__}"
)

#: Fully identified UA for APIs that want the application name and contact.
IDENTIFIED_USER_AGENT = (
    f"{BOT_NAME}/{__version__} (+https://t.me/RadarElCinemaBot; contact: {BOT_CONTACT_EMAIL})"
)


def upstream_user_agent(configured: str | None) -> str:
    """Return a UA that cinema WAFs accept.

    An override that still carries an email, a URL or the token "bot" would be
    rejected by VOX with an HTTP/2 reset, so fall back to the browser-shaped
    default instead of taking the whole poller down.
    """

    value = (configured or "").strip()
    lowered = value.lower()
    if not value or "@" in value or "://" in value or "bot" in lowered:
        return DEFAULT_USER_AGENT
    return value


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


def _env_choice(name: str, default: str, allowed: set[str]) -> str:
    value = _env(name, default).lower()
    return value if value in allowed else default


def _parse_providers(raw: str) -> tuple[str, ...]:
    """Parse the comma-separated ``PROVIDERS`` list; VOX only by default.

    Production pins this in ``fly.toml``.  The other provider modules stay in
    the image, so re-enabling one is only a matter of adding its name here.
    """

    values = tuple(item.strip().lower() for item in raw.split(",") if item.strip())
    return values or ("vox",)


@dataclass(frozen=True)
class Settings:
    # ------------------------------------------------------------------ secrets
    bot_token: str = ""
    admin_id: int = 0
    # Shared fallback for both manual donation methods.  A dedicated value per
    # method lets the operator use a wallet number for Vodafone Cash and an
    # InstaPay address (phone or IPA) for InstaPay.
    donation_phone: str = ""
    donation_vodafone: str = ""
    donation_instapay: str = ""
    channel_id: str | None = None
    bot_username: str = ""

    # ------------------------------------------------------------------ general
    db_path: str = "cinemaradar.sqlite3"
    log_level: str = "INFO"
    timezone: str = "Africa/Cairo"
    provider: str = "vox"
    providers: tuple[str, ...] = ("vox",)
    # classic: HTML + inline keyboards (the default, because Telegram clients
    # that do not render rich messages show their HTML source); auto: rich with
    # a classic fallback; rich: always try.
    ui_renderer: str = "classic"

    # ------------------------------------------------------------------ upstream
    http_base_url: str = "https://egy.voxcinemas.com"
    renaissance_base_url: str = "https://rnscinemas.com"
    premiere_base_url: str = "https://premiere-cinemas.com"
    premiere_api_url: str = "https://mifcentral-api.premiere-cinemas.com"
    http_user_agent: str = DEFAULT_USER_AGENT
    # APIs such as TMDB accept (and prefer) the fully identified UA.
    tmdb_user_agent: str = IDENTIFIED_USER_AGENT
    # VOX resets plain TLS clients.  When curl_cffi is installed and this is set
    # (for example "chrome124"), requests are sent with a Chrome TLS fingerprint.
    http_impersonate: str = ""
    global_rate_limit: float = 4.0  # requests / second
    max_connections: int = 6
    request_timeout: float = 15.0
    max_retries: int = 2
    #: Wait this long after the last failure before announcing recovery, so an
    #: intermittent provider does not send a down/recovered pair every pass.
    http_incident_grace: float = 90.0

    # ------------------------------------------------------------------- caching
    cache_static_ttl: int = 18 * 3600  # branches / halls
    cache_listings_ttl: int = 5 * 60  # movies / dates
    cache_showtimes_ttl: int = 150  # default; watcher passes its own TTL
    cache_coming_soon_ttl: int = 1800  # /movies/comingsoon listing
    cache_movie_details_ttl: int = 7 * 24 * 3600  # duration / rating / language
    cache_poster_ttl: int = 30 * 24 * 3600  # TMDB poster lookup
    cache_stale_ttl: int = 7 * 24 * 3600  # keep stale data for restarts / outages
    # Pre-book dates for Renaissance come from the movie pages, beyond the
    # branch page's ten-day strip.  Refreshed in the background, not per request.
    prebook_dates_ttl: int = 3 * 3600  # how often we re-scan movie pages
    prebook_dates_max_days: int = 120  # horizon for bookable Coming Soon dates
    # Premiere's public API needs a bearer token embedded in its layout bundle.
    premiere_token_ttl: int = 12 * 3600  # re-read the public bundle this often
    # One movie+date response covers every branch, so it is cached per movie
    # rather than per branch.  Ten minutes keeps upstream traffic low.
    premiere_showtimes_ttl: int = 300
    # Discovery's whole-day snapshot (all movies for one date, every branch).
    premiere_snapshot_ttl: int = 300

    # ------------------------------------------------------------------ polling
    #: Screenings today/tomorrow are checked on this fast lane regardless of
    #: their status, so a seat that frees up minutes before the show is caught.
    poll_soon: int = 15
    poll_soon_days: int = 1
    poll_open_with_seats: int = 20
    poll_waiting_for_open: int = 20
    poll_sold_out: int = 25
    poll_far_min: int = 35
    poll_far_max: int = 50
    #: Far dates whose sessions are listed but still have no booking link.  A
    #: booking can open at any moment, so they skip the 35-50 second far band.
    poll_far_waiting: int = 30
    poll_burst: int = 8
    poll_opening_window_minutes: int = 120
    poll_jitter: float = 0.20
    #: One branch/day page serves every movie target in that cinema.  A page
    #: fetched by another movie this many seconds ago is reused instead of
    #: downloading the same HTML again.
    poll_fetch_share: float = 6.0
    #: A target with at least this many active watches is "hot": a missed
    #: alert reaches more people, so it earns the faster lane.
    poll_hot_watch_threshold: int = 3
    #: Multiply a hot target's normal interval by this (0.5 = twice as often).
    poll_hot_watch_speedup: float = 0.5
    #: Hot targets treat dates this far ahead as near, keeping the 20-25 s
    #: lane for the second week instead of dropping into the 35-50 s band.
    poll_hot_watch_days: int = 14
    watch_confirm_delay: float = 1.5
    watch_alert_cooldown: int = 300
    #: Similar alerts about one movie inside this window are marked as a
    #: follow-up with the time of the previous alert, so a burst of cards is
    #: clearly new information instead of looking resent.
    alert_followup_window: int = 12 * 60 * 60
    watcher_tick: float = 1.0
    #: Reconcile watches, expire finished ones and prune old rows this often.
    #: New watches are scheduled as soon as they are created, so this is only a
    #: safety net; it also re-reads the VOX date strip, whose own cache is 20 s.
    watcher_sync_interval: float = 15.0
    far_date_days: int = 7
    all_dates_max: int = 30
    #: How often the branch date list is re-read by the watcher.  Two minutes
    #: keeps a newly opened booking day close to the moment it is published;
    #: the provider's own dates cache is refreshed by the day-page fetches the
    #: watcher already makes, so this mostly adds a cache read, not a request.
    all_dates_refresh: int = 2 * 60
    #: "Follow this movie in every cinema" is re-checked for cinemas that were
    #: not showing the film when the follow was created.  Hourly is enough: a
    #: cinema usually lists a film days before its first session.
    follow_expand_interval: int = 60 * 60
    #: How many future day pages the expansion reads per branch.  Three days
    #: catch a film that just started selling without scanning the whole run.
    follow_expand_dates: int = 3

    # --------------------------------------------------------------- discovery
    discovery_enabled: bool = True
    #: Round-trip time for one branch: overview + a rotating set of future
    #: dates.  One minute keeps alerts close to real time; the shared rate
    #: limiter still paces the watcher alongside it.
    discovery_interval: int = 60
    #: Small spread between branches.  The pass itself already walks branches
    #: one at a time, so a wide jitter only delayed the tail of each cycle.
    discovery_jitter: float = 0.10
    discovery_confirm_delay: float = 1.5
    discovery_confirm_network: bool = False
    discovery_daily_cap: int = 300
    #: A single cinema can never use the whole daily allowance: this is the most
    #: discovery messages one provider may send a user per day.  It keeps a chatty
    #: chain (Renaissance) from starving the others (VOX, Premiere).
    discovery_provider_cap: int = 150
    discovery_flap_window: int = 30 * 60
    #: A movie's schedule updates at one cinema are announced at most this
    #: often.  Cinemas publish a day in several waves (a partial schedule,
    #: then the full one), which used to send several near-identical "new
    #: showtimes" cards for the same film and cinema within minutes.
    discovery_movie_cooldown: int = 3 * 60 * 60
    #: How many future day pages discovery reads per branch and pass.  The
    #: overview only carries the first day, so future dates (pre-sales are
    #: common at VOX) must be rotated through explicitly.  Each fetched date is
    #: remembered, so a full cycle costs one request per date, not per pass.
    discovery_future_dates: int = 4
    coming_soon_interval: int = 1800
    #: Hour of the hourly digest anchor.  Users choose instant or hourly from
    #: Settings; watches always stay instant.
    discovery_digest_hour: int = 21
    #: How long a "new movie" alert waits so branches that list the film in the
    #: same pass are summarised as one card ("started in 5 branches").
    movie_open_group_seconds: int = 30
    #: Most discovery cards a single movie may receive per user per day.
    movie_alert_daily_limit: int = 3
    #: Seconds between checks of the deferred discovery queue.
    delivery_flush_seconds: int = 15

    # ------------------------------------------------------------------- limits
    free_watch_limit: int = 2
    supporter_watch_limit: int = 10
    user_rate_limit_per_minute: int = 30

    # ----------------------------------------------------------------- telegram
    telegram_rate_per_second: float = 25.0
    telegram_per_chat_per_second: float = 1.0

    # ---------------------------------------------------------- circuit breaker
    circuit_failure_threshold: int = 3
    circuit_pause_min: int = 120
    circuit_pause_max: int = 240
    circuit_probe_timeout: int = 20
    backoff_global_max: float = 8.0
    backoff_recovery_step: float = 0.15

    # ------------------------------------------------------------------ support
    # Voluntary manual donation, approved by the admin.  A user may donate more
    # than once; each approved proof keeps the supporter limit.
    donation_min_amount: int = 50

    def donation_account(self, method: str) -> str:
        """Return the account to show for a manual donation method."""

        if method == "instapay":
            return self.donation_instapay or self.donation_phone
        if method == "vodafone_cash":
            return self.donation_vodafone or self.donation_phone
        return ""

    # -------------------------------------------------------------------- imax
    # Local snapshot generated by scripts/update_imax_list.py.  TMDB is only
    # used to normalise ambiguous titles, never as the IMAX source of truth.
    imax_data_path: str = "data/imax_films.json"
    tmdb_read_token: str = ""
    tmdb_timeout: float = 10.0

    # --------------------------------------------------------------------- misc
    watch_retention_days: int = 3
    stats_update_hour: int = 0
    daily_stats_days: int = 30
    broadcast_log_days: int = 90
    #: How often the background maintenance task runs (hours), how long to keep
    #: per-user discovery alerts, and how often a full VACUUM may run (days).
    maintenance_interval_hours: int = 6
    discovery_alert_days: int = 30
    vacuum_days: int = 7
    #: Delete cache entries that were not refreshed for a week.  The job runs
    #: at this interval (hours) and keeps the memory working set small.
    cache_sweep_hours: int = 7 * 24
    # Cross-cinema watch: showtimes before this hour are "morning", at/after are
    # "evening".
    morning_end_hour: int = 17

    @classmethod
    def from_env(cls) -> Settings:
        channel = _env("CHANNEL_ID") or None
        return cls(
            bot_token=_env("BOT_TOKEN"),
            admin_id=_env_int("ADMIN_ID", 0),
            donation_phone=_env("DONATION_PHONE"),
            donation_vodafone=_env("DONATION_VODAFONE") or _env("DONATION_PHONE"),
            donation_instapay=_env("DONATION_INSTAPAY") or _env("DONATION_PHONE"),
            channel_id=channel,
            bot_username=_env("BOT_USERNAME").lstrip("@"),
            db_path=_env("DB_PATH", "cinemaradar.sqlite3"),
            log_level=_env("LOG_LEVEL", "INFO").upper(),
            timezone=_env("TIMEZONE", "Africa/Cairo"),
            provider=_env("PROVIDER", "vox").lower(),
            providers=_parse_providers(_env("PROVIDERS", "")),
            ui_renderer=_env_choice("UI_RENDERER", "classic", {"auto", "rich", "classic"}),
            http_base_url=_env("VOX_BASE_URL", "https://egy.voxcinemas.com"),
            renaissance_base_url=_env("RENAISSANCE_BASE_URL", "https://rnscinemas.com"),
            premiere_base_url=_env("PREMIERE_BASE_URL", "https://premiere-cinemas.com"),
            premiere_api_url=_env(
                "PREMIERE_API_URL", "https://mifcentral-api.premiere-cinemas.com"
            ),
            http_user_agent=_env("HTTP_USER_AGENT", DEFAULT_USER_AGENT),
            tmdb_user_agent=_env("TMDB_USER_AGENT", IDENTIFIED_USER_AGENT),
            http_impersonate=_env("HTTP_IMPERSONATE"),
            global_rate_limit=_env_float("GLOBAL_RATE_LIMIT", 4.0),
            max_connections=_env_int("MAX_CONNECTIONS", 6),
            request_timeout=_env_float("REQUEST_TIMEOUT", 15.0),
            max_retries=_env_int("MAX_RETRIES", 2),
            http_incident_grace=_env_float("HTTP_INCIDENT_GRACE", 90.0),
            cache_static_ttl=_env_int("CACHE_STATIC_TTL", 18 * 3600),
            cache_listings_ttl=_env_int("CACHE_LISTINGS_TTL", 5 * 60),
            cache_showtimes_ttl=_env_int("CACHE_SHOWTIMES_TTL", 150),
            cache_coming_soon_ttl=_env_int("CACHE_COMING_SOON_TTL", 1800),
            cache_movie_details_ttl=_env_int("CACHE_MOVIE_DETAILS_TTL", 7 * 24 * 3600),
            cache_poster_ttl=_env_int("CACHE_POSTER_TTL", 30 * 24 * 3600),
            cache_stale_ttl=_env_int("CACHE_STALE_TTL", 7 * 24 * 3600),
            prebook_dates_ttl=_env_int("PREBOOK_DATES_TTL", 3 * 3600),
            prebook_dates_max_days=_env_int("PREBOOK_DATES_MAX_DAYS", 120),
            premiere_token_ttl=_env_int("PREMIERE_TOKEN_TTL", 12 * 3600),
            premiere_showtimes_ttl=_env_int("PREMIERE_SHOWTIMES_TTL", 300),
            premiere_snapshot_ttl=_env_int("PREMIERE_SNAPSHOT_TTL", 300),
            poll_soon=_env_int("POLL_SOON", 15),
            poll_soon_days=_env_int("POLL_SOON_DAYS", 1),
            poll_open_with_seats=_env_int("POLL_OPEN_WITH_SEATS", 20),
            poll_waiting_for_open=_env_int("POLL_WAITING_FOR_OPEN", 20),
            poll_sold_out=_env_int("POLL_SOLD_OUT", 25),
            poll_far_min=_env_int("POLL_FAR_MIN", 35),
            poll_far_max=_env_int("POLL_FAR_MAX", 50),
            poll_far_waiting=_env_int("POLL_FAR_WAITING", 30),
            poll_burst=_env_int("POLL_BURST", 8),
            poll_opening_window_minutes=_env_int("POLL_OPENING_WINDOW_MINUTES", 120),
            poll_fetch_share=_env_float("POLL_FETCH_SHARE", 6.0),
            poll_hot_watch_threshold=_env_int("POLL_HOT_WATCH_THRESHOLD", 3),
            poll_hot_watch_speedup=_env_float("POLL_HOT_WATCH_SPEEDUP", 0.5),
            poll_hot_watch_days=_env_int("POLL_HOT_WATCH_DAYS", 14),
            poll_jitter=_env_float("POLL_JITTER", 0.20),
            watch_confirm_delay=_env_float("WATCH_CONFIRM_DELAY", 1.5),
            watch_alert_cooldown=_env_int("WATCH_ALERT_COOLDOWN", 300),
            alert_followup_window=_env_int("ALERT_FOLLOWUP_WINDOW", 12 * 60 * 60),
            watcher_tick=_env_float("WATCHER_TICK", 1.0),
            watcher_sync_interval=_env_float("WATCHER_SYNC_INTERVAL", 15.0),
            far_date_days=_env_int("FAR_DATE_DAYS", 7),
            all_dates_max=_env_int("ALL_DATES_MAX", 30),
            all_dates_refresh=_env_int("ALL_DATES_REFRESH", 2 * 60),
            follow_expand_interval=_env_int("FOLLOW_EXPAND_INTERVAL", 60 * 60),
            follow_expand_dates=_env_int("FOLLOW_EXPAND_DATES", 3),
            discovery_enabled=_env_bool("DISCOVERY_ENABLED", True),
            discovery_interval=_env_int("DISCOVERY_INTERVAL", 60),
            discovery_jitter=_env_float("DISCOVERY_JITTER", 0.10),
            discovery_confirm_delay=_env_float("DISCOVERY_CONFIRM_DELAY", 1.5),
            discovery_confirm_network=_env_bool("DISCOVERY_CONFIRM_NETWORK", False),
            discovery_daily_cap=_env_int("DISCOVERY_DAILY_CAP", 300),
            discovery_provider_cap=_env_int("DISCOVERY_PROVIDER_CAP", 150),
            discovery_flap_window=_env_int("DISCOVERY_FLAP_WINDOW", 30 * 60),
            discovery_movie_cooldown=_env_int("DISCOVERY_MOVIE_COOLDOWN", 3 * 60 * 60),
            discovery_future_dates=_env_int("DISCOVERY_FUTURE_DATES", 4),
            coming_soon_interval=_env_int("COMING_SOON_INTERVAL", 1800),
            discovery_digest_hour=_env_int("DISCOVERY_DIGEST_HOUR", 21),
            movie_open_group_seconds=_env_int("MOVIE_OPEN_GROUP_SECONDS", 30),
            movie_alert_daily_limit=_env_int("MOVIE_ALERT_DAILY_LIMIT", 3),
            delivery_flush_seconds=_env_int("DELIVERY_FLUSH_SECONDS", 15),
            free_watch_limit=_env_int("FREE_WATCH_LIMIT", 2),
            supporter_watch_limit=_env_int("SUPPORTER_WATCH_LIMIT", 10),
            user_rate_limit_per_minute=_env_int("USER_RATE_LIMIT_PER_MINUTE", 30),
            telegram_rate_per_second=_env_float("TELEGRAM_RATE_PER_SECOND", 25.0),
            telegram_per_chat_per_second=_env_float("TELEGRAM_PER_CHAT_PER_SECOND", 1.0),
            circuit_failure_threshold=_env_int("CIRCUIT_FAILURE_THRESHOLD", 3),
            circuit_pause_min=_env_int("CIRCUIT_PAUSE_MIN", 120),
            circuit_pause_max=_env_int("CIRCUIT_PAUSE_MAX", 240),
            circuit_probe_timeout=_env_int("CIRCUIT_PROBE_TIMEOUT", 20),
            backoff_global_max=_env_float("BACKOFF_GLOBAL_MAX", 8.0),
            backoff_recovery_step=_env_float("BACKOFF_RECOVERY_STEP", 0.15),
            donation_min_amount=_env_int("DONATION_MIN_AMOUNT", 50),
            imax_data_path=_env("IMAX_DATA_PATH", "data/imax_films.json"),
            tmdb_read_token=_env("TMDB_READ_TOKEN"),
            tmdb_timeout=_env_float("TMDB_TIMEOUT", 10.0),
            watch_retention_days=_env_int("WATCH_RETENTION_DAYS", 3),
            stats_update_hour=_env_int("STATS_UPDATE_HOUR", 0),
            daily_stats_days=_env_int("DAILY_STATS_DAYS", 30),
            broadcast_log_days=_env_int("BROADCAST_LOG_DAYS", 90),
            maintenance_interval_hours=_env_int("MAINTENANCE_INTERVAL_HOURS", 6),
            discovery_alert_days=_env_int("DISCOVERY_ALERT_DAYS", 30),
            vacuum_days=_env_int("VACUUM_DAYS", 7),
            cache_sweep_hours=_env_int("CACHE_SWEEP_HOURS", 7 * 24),
            morning_end_hour=_env_int("MORNING_END_HOUR", 17),
        )

    @property
    def channel_chat_id(self) -> int | str | None:
        if not self.channel_id:
            return None
        value = self.channel_id.strip()
        try:
            return int(value)
        except ValueError:
            return value


settings = Settings.from_env()
