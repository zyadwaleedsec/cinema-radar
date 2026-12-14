# Changelog

All notable changes to Cinema Radar are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
the project uses [Semantic Versioning](https://semver.org):

- **MAJOR** — a change every user must adapt to.
- **MINOR** — a new capability that stays backward compatible.
- **PATCH** — a fix or copy change with no behaviour change.

## [5.7.0] - 2026-12-15

### Removed

- **Movie and showtime discovery alerts are gone.** The bot no longer sends
  unsolicited alerts about new movies, new dates, new showtimes or Coming Soon
  titles, and no longer posts to a public channel. Every message now belongs to
  a watch the user created. The discovery job, broadcaster queue and their
  handler module were deleted, along with the automatic subscription created
  during onboarding.
- **The Advanced settings screen is gone.** «امسح بياناتي» now sits on the main
  Settings screen next to the language button. Old `set:disc`,
  `set:advanced`, `set:delivery`, `set:branches`, `fb:*`, `dl:*`, `ds:*`,
  `dw:*` and `dwm:*` buttons still answer with a short "feature removed"
  message instead of failing silently.
- `CHANNEL_ID`, every `DISCOVERY_*` setting, `BROADCAST_LOG_DAYS`,
  `DISCOVERY_ALERT_DAYS`, `MOVIE_ALERT_DAILY_LIMIT`, `MOVIE_OPEN_GROUP_SECONDS`
  and `DELIVERY_FLUSH_SECONDS` were removed from configuration and
  `.env.example`.
- `/status` now reports the global upstream success/error state instead of
  per-provider discovery metrics, and `/admin` no longer shows discovery
  counters.

### Changed

- Onboarding no longer creates an alert subscription; consent completes setup
  directly on the dashboard.
- Help text, `/settings` and the README no longer mention turning on movie
  alerts. The settings screen now contains language, data deletion and home.
- `notifier.py` sends watch alerts only. The legacy `subscriptions`,
  `known_state`, `broadcast_log`, `discovery_queue`, `discovery_alerts` and
  `discovery_actions` tables remain in existing databases unused, like
  `required_seats`; no destructive migration runs. `/delete_me` still clears
  their user rows.

### Fixed

- Regression tests cover the removed modules, the simplified Settings screen,
  the absence of discovery offers, onboarding without a subscription, and the
  legacy-callback responder, while watch and new-day alerts remain covered.

## [5.6.1] - 2026-12-14

### Removed

- **The seat-count option is gone.** VOX publishes a sold-out / available
  state, not a live seat count, so the "how many seats?" step could never
  filter anything: `seats_available` is always `null`. The add flow no longer
  asks for a number, **Manage watch** no longer shows a seat button, and watch
  cards no longer print a "N seats or more" line. Sold-out and linkless
  sessions still get no booking button.
- Old `w:seats:`, `ws:` and `add:seats` buttons that may still be open in a
  chat now answer with a short explanation instead of failing silently.

### Changed

- **Seat alerts are described honestly.** The supported alert is the one that
  really fires: a sold-out show becoming bookable again. Copy, help text and
  the availability promise no longer claim live seat counts or "N seats or
  more". VOX now declares `SEAT_DATA_RETURNS` like the other count-less
  providers, and `SEAT_DATA_COUNTS` remains available for a future cinema
  that actually publishes counts.
- Availability filtering now depends only on the show not being `SOLD_OUT`
  and having a `booking_url`; a legacy `required_seats` value is ignored.

### Fixed

- Regression tests cover the removed picker and button, the ignored threshold,
  the sold-out → bookable watcher alert, and the corrected bilingual copy.

## [5.6.0] - 2026-12-14

### Added

- **Every watch shows what is bookable right now.** The card you get when a
  watch is created now carries one exact booking button per usable session,
  not just the day page. The same block is added when an existing watch is
  opened from My watches or a `?start=w…` deep link, so "what can I book?"
  is answered before the settings list starts.
- **All-days and all-cinemas watches are explicit about the day.** Opening an
  all-days watch checks **today** only, and an all-cinemas follow checks today
  at **every branch in the group**, grouping the sessions by branch. Creation
  still uses the day chosen in the flow: the single-branch card re-reads it
  fresh, while window and follow cards reuse the day snapshot the flow already
  fetched, so confirmation adds no request.
- Opening a watch acknowledges the tap immediately and then reads from the
  showtime cache (150 seconds), so repeated opens do not hammer the cinema.
  Settings changes re-render the card without another fetch.

### Safety

- **A button never implies a seat that is not there.** Sessions marked sold
  out, sessions without a booking link, and sessions with fewer than the
  watch's required seats are listed with their real status but never get a
  booking button. If the cinema cannot be reached — or the data came from a
  stale cache — the card shows an honest "couldn't read it" / "nothing today"
  message with no session buttons. Booking and seat-map pages are never
  fetched; the bot only builds links.
- New-day watches keep their old behaviour: they are not tied to a screening,
  so opening one shows the settings with no availability fetch and no
  availability block.

## [5.5.5] - 2026-12-14

### Fixed

- **Every show named on a card now has its own button.** A multi-session alert
  keeps the branch day page as its main button, but also adds one exact
  booking button per seat-available session. A reader can open the 22:30
  Standard show directly instead of hunting for it on the day page. A
  sold-out session never gets a button. Single-session cards keep their exact
  booking link.
- Regression test covers a multi-session card: each named session maps to its
  own booking URL while the day page stays available as the fallback.

## [5.5.4] - 2026-12-14

### Fixed

- **A booking link no longer pretends a full show has seats.** VOX can keep
  or re-add a booking link while the session is still marked sold out. The
  watcher and discovery now wait for the session itself to turn available
  before alerting; a link alone never triggers "booking opened" or "seats came
  back". The link is still remembered so a later real sell-out return is
  reported correctly.
- **Reopened alerts only promise seats when the count is known.** When the
  cinema publishes no seat count, the card now says the booking link is back
  and asks the reader to check the seats, instead of claiming seats returned.
  Cards with a real freed-seat count keep the existing "seats are back" copy.
- **Alerts open the exact showtime or day they name.** A single-session alert
  keeps its booking link even for a movie-wide watch. A multi-session alert
  opens the branch day page for the event's date instead of a generic movie
  page that could default to a different, already-full day. This also fixes
  all-dates watches, which store `date="*"` and previously fell back to the
  movie page.
- Regression tests cover a sold-out session with a link, the later status
  change, the reopened copy with and without a seat count, and the corrected
  single-session and all-dates links.

## [5.5.3] - 2026-12-13

### Changed

- **Popular watches get the fast lane.** A target with at least three active
  watches now treats the next 14 days as near and polls at half the normal
  interval, never faster than every 8 seconds. A busy release is checked every
  10–12 seconds through its second week, while quiet targets keep the
  low-volume cadence. The interval is recalculated from the live watch count
  after every poll, so a target speeds up as soon as more people join it.
- **One page serves every movie at a cinema.** When several films are watched
  at the same cinema and date, a branch page fetched by one target is reused by
  the others for six seconds instead of downloading the same HTML again. The
  faster lane therefore costs far fewer upstream requests and is less likely
  to trip a rate limit.

## [5.5.2] - 2026-12-13

### Fixed

- **Each watch gets its own alert.** Duplicate suppression is now scoped to
  the individual watch instead of the user, so someone who keeps two
  overlapping watches — for example one day and all dates — receives a message
  for each one. Different users were already isolated, and one person's alert
  still cannot silence anyone else's.

## [5.5.1] - 2026-12-13

### Fixed

- **Every watcher gets the alert, not just the first one.** Seat and booking
  alerts were deduplicated by cinema, movie and showtime across all users, so
  when several people watched the same session only the first watch received
  the message and the rest stayed silent. Duplicate suppression is now scoped
  to each user. Regression tests cover two watchers on the same day watch, the
  same new date and the same seat alert.

## [5.5.0] - 2026-12-13

### Changed

- **Every screen breathes.** All user-facing copy in both languages now uses
  shorter sentences, a blank line between thoughts, and a calmer, scannable
  rhythm — dashboard, onboarding, help, privacy, the add-watch flow,
  confirmations, watches, alerts, settings, support, feedback, discovery cards
  and errors.
- **Arabic reads naturally right to left.** Alert and discovery cards start
  each line RTL and keep Latin hall names and times inside LTR isolates, so
  mixed lines never flip.
- Copy-only release: no behaviour, data, or button changes.

## [5.4.0] - 2026-12-12

### Added

- **The whole new day in one card.** When a new day opens for booking, the
  alert now lists every hall and every showtime — no cap, no "and 8 more" tail.
  Halls follow the order people ask for (MAX, Standard, Gold, 4DX, then the
  rest) and the times inside each hall stay in chronological order.
- **One tap per showtime.** Every session with a booking link gets its own
  button (`MAX · 6:00 م`) so the reader lands straight in the show they want.
  The branch's day page stays as a safety net, and the card is sent as text
  instead of a clipped caption when the full list would not fit.

### Changed

- **More natural Arabic direction.** The new-day card starts every line RTL and
  isolates Latin hall names and times, so `MAX · 6:00 م` never flips on a
  right-to-left client.

## [5.3.3] - 2026-12-12

### Changed

- **Brighter, warmer screens.** Emoji-led cards, playful one-liners and a
  sparkle divider give every screen more colour without losing the calm
  spacing. Picker screens (cinema, branch, date, movie, showtime) now explain
  each option in a tidy list instead of a wall of text.
- **Friendlier empty states and loaders.** "No dates", "no showtimes",
  "no watches" and the loading screens now sound human, with a clear next step.
- **Consistent button rhythm.** Cancel, next, previous, skip and support buttons
  now lead with an emoji, matching the rest of the interface.

## [5.3.2] - 2026-12-12

### Changed

- **Calmer, more consistent screens.** A quieter full-width divider, italic step
  progress, tighter alert-type and settings cards, and one emoji-first style for
  buttons — the whole bot now follows the same visual rhythm.
- **Clearer confirmation prompts.** Confirmation screens end with a calm
  "all good?" line instead of a trailing check on the instruction.

## [5.3.1] - 2026-12-12

### Changed

- **Cleaner Cairo movie list.** Films playing in both Cairo branches now show
  just their title instead of a repeated "الماظة + مول مصر" tag. The
  one-branch warning (`... بس ⚠️`) stays on the films that need it, so the
  list is easier to scan.

## [5.3.0] - 2026-12-12

### Added

- **"فرعين القاهرة فقط" opens a movie list.** Choosing the Cairo shortcut now
  lists every movie currently at City Centre Almaza and Mall of Egypt instead
  of asking for a typed title. Repeated titles appear once, and each row says
  which of the two branches has it.
- **"Only in one branch" is called out.** A film that is only listed at one of
  the two Cairo branches is marked `... بس ⚠️` in the list and repeated on the
  date, confirmation and created-watch screens.
- **Grouped new-day watch for the Cairo pair.** The date screen offers
  "🆕 راقب فتح يوم جديد" for the Cairo two-branch scope and for any single VOX
  branch. The Cairo watch is one logical group covering both branches; if the
  film is only at one today, the other branch joins the same watch as soon as
  it lists the film. "All VOX branches" keeps its existing search flow and has
  no new-day button.
- **Group scope is stored.** Watches now remember whether their group is
  Cairo-only or all branches, so follow expansion stops at the chosen scope and
  a Cairo watch never grows into Alexandria.

### Fixed

- **Unreachable branches are named.** If one Cairo branch does not return
  listings, the movie list says so explicitly instead of implying the film is
  only showing at the other branch.
- **Grouped follows keep their alert mode.** Adding a branch to a follow no
  longer resets that branch to "all alerts" when the group was created as a
  new-day watch.

## [5.2.1] - 2026-12-12

### Fixed

- **Language + privacy now land on the home page.** Accepting the consent
  notice marks the account ready, creates the default movie/showtime alerts and
  opens the dashboard directly. The welcome/onboarding screen with "start" and
  "skip" is no longer shown first.
- **VOX-only mode never shows the empty cinema picker.** Back from the
  all-cinema date screen (and old Back buttons) now returns to the branch list
  with the three VOX names followed by the Cairo and all-branch shortcuts,
  instead of a screen that only contains a single "VOX" button.
- Existing users who already accepted the notice also go straight home when the
  language picker runs; a parked deep link is still resumed.

## [5.2.0] - 2026-12-12

### Added

- **"فرعين القاهرة فقط" one-tap shortcut.** The add-watch branch picker now
  lists the three VOX branches first, then the two-branch Cairo shortcut, then
  "كل فروع فوكس". The Cairo group is City Centre Almaza and Mall of Egypt only;
  Alexandria is never included.
- **The same shortcut in Settings → favourite branches.** "فرعين القاهرة فقط"
  selects the two Cairo branches and the advanced screen shows that label.
  Choosing "كل فروع فوكس" clears the saved filter (every branch), and manually
  selecting every branch is normalised the same way.
- **Scoped confirmations and empty states.** Window, follow and no-showtime
  screens name the chosen scope (فرعين القاهرة / كل فروع فوكس) instead of
  always saying "every VOX branch".
- **Scoped all-cinema searches.** The Cairo shortcut filters both the date strip
  and the collected showtimes to the two Cairo branches.

### Notes

- The branch preference still applies to discovery alerts only. Existing
  watches keep their own branches, and the shortcut never edits them.

## [5.1.1] - 2026-12-12

### Fixed

- **Refunded seats are no longer called a new booking.** When VOX removes the
  booking link from a sold-out session and a refund brings it back, the card
  now says "seats came back" (كراسي رجعت متاحة) instead of "booking opened".
  Discovery remembers which sessions were bookable before, and watch snapshots
  do the same so individual watches make the same distinction.
- **The booking-opened date line is gone.** Cards keep only the actual screening
  date (e.g. "النهاردة" / "22/12"), so a refund alert no longer shows today's
  date next to the show date.

## [5.1.0] - 2026-12-12

### Changed

- **Faster VOX alerts.** The full VOX scan now runs every minute instead of two,
  the cheap overview probe every 20 seconds instead of 30, and the date strip
  used by "all dates" watches every 20 seconds instead of 30. Far-date watches
  poll every 35–50 seconds instead of 90–150, unbookable far dates every 30
  seconds instead of 45, and open/waiting/sold-out dates every 20–25 seconds.
  Confirmation reads are unchanged, so the extra speed does not cost accuracy.
- **Faster new-movie cards.** The branch-grouping window is 30 seconds instead
  of five minutes, and the deferred queue is checked every 15 seconds instead
  of every minute. The upstream rate limit stays at four requests per second
  and hourly subscriptions keep their chosen digest.
- **Alert latency is now logged.** Every discovery card records how many
  seconds passed between the scan that detected the event and the Telegram
  send, so the next round of tuning is measured instead of guessed.

## [5.0.0] - 2026-12-12

### Changed

- **The bot now runs VOX only.** A single `PROVIDERS=vox` setting drives
  discovery, branches and alerts; the Renaissance, Premiere and Scene modules
  stay in the codebase and can be re-enabled by adding their names to that
  setting. Existing non-VOX watches are closed, not deleted.
- **Much simpler Settings.** The main screen now has three choices: movie and
  showtime alerts, language, and Advanced options. The branch preference,
  instant/hourly delivery and account deletion live under Advanced. The event
  type filter is gone: every subscription receives every kind, and each watch's
  own alert mode stays the authority.
- **Seat-return alerts are always on.** The global switch was removed; a watch's
  own alert mode still decides whether seat changes are included.
- **New subscriptions default to instant delivery.** Existing users keep their
  chosen hourly digest; the daily option was removed.
- **The follow-everything option is now "كل فروع فوكس" / "All VOX branches".**
  Onboarding, help, seat notes and the disclaimer no longer mention other
  cinemas.
- **Discovery never delivers a disabled cinema.** Events already queued for a
  provider that is no longer enabled are dropped instead of sent after a
  provider switch.

### Fixed

- **Bot taps no longer wait behind CPU throttling.** The faster VOX scan kept
  the single shared vCPU saturated, and Fly reported 80-90% CPU steal, so every
  menu tap queued for seconds. The machine now has two shared CPUs with the same
  512 MB memory footprint, leaving headroom for discovery and interactive
  screens.

## [4.9.1] - 2026-12-10

### Changed

- **VOX full discovery every two minutes.** The cheap overview probe now runs
  every 30 seconds and the watcher refreshes the VOX date strip every 30
  seconds, so a newly opened booking day is usually detected in under a
  minute. The other cinemas keep the five-minute full scan.
- The watcher reconciliation sweep runs every 15 seconds, and production
  far-date seat polling is back to the 90-150 second band. This shortens the
  gap between a booking opening and its alert without changing the rate limit.

## [4.9.0] - 2026-12-10

### Added

- **VOX new-day fast lane.** Between the slower full discovery scans, the bot
  now reads only the VOX branch page once a minute. A newly published booking
  day is spotted there and a full scan runs immediately, so the
  "new date opened" alert no longer waits for the global discovery interval.
  The three future day pages are still read on the slower cadence, so the fast
  check does not multiply the heavy requests.
- **One-minute "new day" watches on VOX.** A watch created with
  "🆕 Watch a new day open" refreshes the VOX date strip every minute instead
  of waiting for the five-minute all-dates refresh. Other cinemas keep their
  existing cadence.

### Changed

- Production still runs full discovery every five minutes and keeps the
  existing rate limits; the VOX fast lane is an extra one-request overview
  check, not a second full scan.

## [4.8.0] - 2026-12-02

### Added

- **A new hall type on a day that was already on sale gets its own alert.**
  Discovery now remembers which formats (Standard, MAX, IMAX, 4DX, VIP...) each
  fully-read day already had. When a new one appears later, one card names the
  cinema, the day, the new format, the formats that were already there and the
  opening sessions, with a button to the whole day's showtimes. The first read
  of a day stays silent, a brand-new day keeps its "new date" card, and a
  format that only arrived with a brand-new movie is covered by that movie's
  card.
- **Opt-in event type in Settings:** "أنواع حفلات جديدة" / "New hall types".
  New accounts get it by default; existing accounts choose it in Settings.
- **VOX and Premiere only.** Renaissance often lists several formats under one
  heading, so its label is the first one and would create false cards.

### Changed

- A new-format card absorbs the duplicate "new showtimes" card for the same
  sessions. Users who switch the format card off still receive the showtimes
  card as before.

## [4.7.0] - 2026-11-28

### Added

- **Stale data is named, never hidden.** When a screen has to reuse cached
  showtimes because a cinema did not answer, the footer now says which cinema
  is old, how old it is, and that the bot is fetching the latest (for example
  "بيانات فوكس قديمة — آخر تحديث قبل 15 دقيقة. بنحاول نجيب الأحدث دلوقتي.").
  Poster captions get the same line, trimmed to Telegram's caption limit.
  Fresh data adds nothing.

### Fixed

- **Cached copies now carry a real age across restarts.** Entries were stamped
  with a monotonic clock but compared with wall time, so persisted data looked
  ancient and was re-fetched. The cache stamps its own clock now, which makes
  both the reuse window and the age in the notice accurate.

## [4.6.0] - 2026-11-28

### Added

- **A one-tap offer to turn watch owners into discovery subscribers.** Opening
  the watch list, or creating a watch, now shows a "Turn on new-movie alerts"
  button to accounts that never chose that setting (accounts created before the
  default existed). Tapping it switches cinema-wide alerts on immediately;
  "Not now" records the choice so the offer never appears again. Users who
  already stopped these alerts are never asked again.

## [4.5.1] - 2026-11-16

### Fixed

- **Outage notices no longer flap.** When one cinema (Premiere) timed out while
  VOX and Renaissance kept answering, every healthy response looked like a
  recovery and the next timeout looked like a new outage, so the admin got a
  down/recovered pair every few minutes. Only a successful response from the
  cinema that failed can announce recovery now, and only after a
  `HTTP_INCIDENT_GRACE` (90 s) quiet window. Discovery transport failures are
  also logged as warnings instead of full tracebacks.

## [4.5.0] - 2026-11-15

### Added

- **Richer alert cards.** A single-movie card now carries a short synopsis
  (220 characters, cut at a word boundary), the IMAX verdict when it is known,
  and a **Watch trailer** button. Watch alerts and reminders show the synopsis
  too; multi-movie digests stay compact.

### Changed

- **Hourly digest is now the default** for discovery alerts, for new and
  existing users. The original `instant` default is migrated once, so a user
  who explicitly picks instant later keeps it. Watches are still instant, and
  Settings still offers instant, hourly and daily.

## [4.4.1] - 2026-11-15

### Changed

- The new-movie gathering window is now **five minutes** instead of ten, so a
  film that opens in several branches is summarised sooner. The value stays
  configurable with `MOVIE_OPEN_GROUP_SECONDS`.

## [4.4.0] - 2026-11-15

### Added

- **Choose how often discovery alerts arrive.** Settings now offers
  **instant**, **hourly** or **daily** delivery (daily at 21:00 local by
  default). Watch alerts stay instant; the setting only quiets movie, new-day
  and new-showtime news. Deferred cards are stored in the database, so a
  redeploy inside the window does not lose them.
- **One card for a film that opens in several branches.** A new-movie alert
  waits ten minutes, then merges every branch that listed the film into a
  single card that names the cinema and the branches ("started in 5 branches").
  A single-branch opening still ships normally at the end of the window.
- **Per-movie daily limit.** One movie can produce at most three discovery
  cards per user per day, so a rolling release on many branches no longer fills
  the chat.
- **Guided start.** New users see one welcome screen with three steps and a
  button that starts the real flow immediately (cinema → branch → movie),
  instead of three informational screens.

### Changed

- Settings shows the current discovery frequency next to the alert toggles,
  and the picker explains what each mode does.
- Long movie titles that opened in several branches are disambiguated with the
  branch name on the "watch movie" buttons.

## [4.3.0] - 2026-11-15

### Added

- **Weekly cache cleanup.** A background job drops every cache entry that was
  not refreshed for seven days (old day pages, posters, closed menus, expired
  alert-dedupe keys). The bot's memory working set stays small between
  restarts instead of growing for weeks. The interval is configurable with
  `CACHE_SWEEP_HOURS` (default `168`).

### Changed

- **Clearer alert copy in Arabic and English.** Every watch alert now says what
  the change means and what to do next ("Booking opened for this show", "These
  showtimes are bookable now", "the show was full and seats came back") instead
  of short generic lines. The footer states plainly that the message comes from
  a watch the user created and that booking happens on the cinema's site.
- **Discovery cards explain themselves.** New-movie, new-day, new-showtime and
  booking-opened cards say whether the first showtimes appeared, a whole day
  went on sale, or extra sessions were added. The digest header names the
  cinema source and the footer explains that tapping "Watch movie" sends
  alerts for that film.
- Reminder cards open with "Reminder about the watch you set" and explain that
  the status shown is the latest the bot has.

## [4.2.0] - 2026-11-12

### Added

- **Repeated alerts are now unmistakably new.** Every alert carries the time it
  was sent, and when the same movie was already announced to that user in the
  last 12 hours the card opens with "🔁 إشعار جديد عن نفس الفيلم" plus the time
  of the previous alert. A burst of cards about one film can no longer look
  like the same message delivered twice.
- Watch alerts and discovery cards share one alert history, so a discovery
  alert followed by a watch alert for the same movie is marked as a follow-up
  too.

## [4.1.1] - 2026-11-11

### Fixed

- "🎟️ See all showtimes" now opens the cinema's own day page, so a VOX card
  can never send the reader to another cinema's site (the movie page link is
  also forced to the card's provider).
- VOX listings that repeat one show under **GOLD** (a premium seat/lounge
  class) and **Standard** no longer label the whole card "Gold": the Standard
  entry wins when both share the same movie, day and time. A Gold-only
  screening, such as a real Gold auditorium, keeps its Gold label.

## [4.1.0] - 2026-11-11

### Added

- **Follow this movie in every cinema.** After picking a date, the movie
  picker offers one logical watch that covers every show of that film at
  every cinema, on every date. It alerts on a new showtime, a new day, booking
  opening, and seats opening or coming back — whichever happens first.
- A cinema that starts showing the film later joins the same follow
  automatically (checked hourly), with no extra watch slot used.
- The follow appears once in **🎟️ My watches** as "كل السينمات · N فرع",
  and changes to its alert type, seat threshold, snooze or delete apply to
  every branch at once.

### Changed

- An all-cinemas follow has no expiry date: it stays open as long as the film
  is playing and as new days open.

## [4.0.1] - 2026-11-10

### Fixed

- A background fetch that outlives shutdown no longer logs
  "Database is not connected" or reports a false VOX parse error. Cache writes
  are skipped once SQLite is closed, and the in-memory entry is kept.

## [4.0.0] - 2026-11-10

### Changed

- Seat controls now match what each cinema actually publishes:
  - **VOX** has live seat counts, so the seat mode and the 1–10 threshold stay.
  - **Renaissance** reports only whether a show is sold out, so its seat mode
    alerts when a sold-out show comes back, with no threshold.
  - **Premiere** publishes neither counts nor a sold-out flag, so the seat mode
    is hidden instead of offering an alert that can never fire.
  - **Scene** remains disabled (its edge blocks our host with HTTP 403).
- Settings and Help now include a short seat-data summary, and the watch
  screens explain the limitation for the chosen cinema.
- This release also includes the 3.19.x work: new-day alerts are separate from
  seat alerts, scans are faster, discovery allowances are larger, and the
  broadcaster queue applies backpressure.

## [3.19.1] - 2026-11-10

### Changed

- A new-day alert is now purely about booking opening: **"📅 يوم جديد فتح
  للحجز"**, with no seat count or seat wording, so it can never be confused
  with a seat alert.
- Seat alerts now say **"🪑 كراسي رجعت في حفلة"** when the show was sold out,
  and **"🪑 كراسي متاحة دلوقتي"** when seats open for the first time or the
  count rises. Movie-wide alerts follow the same distinction.
- Watch mode labels now read "لما كراسي تتاح أو ترجع" and "لما يوم جديد يفتح
  للحجز", and discovery digests say "فتح الحجز ليوم جديد".
- The same wording is mirrored in English.

## [3.19.0] - 2026-11-10

### Changed

- The watcher fast lane for today and tomorrow is now 15 seconds instead of
  30; open/waiting shows poll every 25 seconds, sold-out shows every 30, and
  far dates every 90–150 seconds instead of 180–300.
- Discovery runs every minute instead of every three, and reads four future
  day pages per branch instead of two.
- Discovery allowances per user rose from 100 to 300 messages/day, with a
  per-cinema share of 150 instead of 50.
- Schedule-card cooldown dropped from 6 h to 3 h, Coming Soon refresh from
  one hour to 30 minutes, and the all-dates list cap from 21 to 30 days.
- The upstream budget rose to 4 requests/second over 6 connections, with two
  retries and a 15-second timeout.
- The broadcaster queue is now bounded, so a discovery burst applies
  backpressure instead of growing memory without limit.

## [3.18.1] - 2026-11-10

### Fixed

- Scene Cinemas is no longer enabled by default. Its Cloudflare edge answers
  HTTP 403 to our hosting provider from both Frankfurt and Paris, with plain
  or browser headers, so every discovery pass only logged a failed branch and
  no Scene data could ever be read.
- The Scene provider code remains in the repository for networks the cinema
  accepts; enable it explicitly with `PROVIDERS=...,scene`.

## [3.18.0] - 2026-11-10

### Added

- Scene Cinemas provider code: Cairo Festival City and District 5, including
  IMAX with Laser, ScreenX, 4DX, Premiere and Standard.
- Pre-sale dates that are listed on a movie's own page are included in the
  date picker, even when they are outside the branch's ten-day strip.
- When a user follows a Scene movie, alerts can link to the right branch site.
  (The provider is disabled by default, see 3.18.1.)

### Changed

- Scene has no seat counts and no sold-out flag, so the seat mode and its
  threshold button are hidden for Scene watches instead of offering an alert
  that can never fire.
- A Scene session only appears once it is bookable; the "booking opened" mode
  treats a new session as a booking opening and uses the matching wording.
- Sessions after midnight are moved to their real calendar date, so a 00:30
  show is watched and expires on the correct day.

## [3.17.0] - 2026-11-10

### Added

- Alerts that cover a whole movie or several screenings now carry a clear
  "🎟️ See all showtimes" button that opens the movie page, instead of a link
  to one session.

### Changed

- Long time lists show the first four times and say exactly how many are left
  ("و4 حفلات كمان"), instead of a vague "and more".
- Discovery pages are numbered "صفحة 1 من 3" and say how many updates that page
  carries. Every page except the last points to the next message.
- Alert sections use the same single blank line as the rest of the bot.

## [3.16.0] - 2026-11-10

### Changed

- Every screen now follows one spacing rhythm: a single blank line between
  sections, and related lines stacked together with no gaps. This removes the
  uneven gaps on the dashboard, settings, help, privacy and alert screens.
- The dashboard reads as a card: greeting and watch count together, then the
  closest watch, then the hint.
- Settings shows a compact summary with one line per value instead of bullets
  and repeated explanations.
- A watch row now shows the movie, the place and date, the showtime state, and
  the alert type on separate lines.
- Help and privacy no longer stretch their sections with extra blank lines.

### Fixed

- The watch list no longer leaves double gaps between watches.
- The snooze state uses its own icon instead of repeating the alert bell.

## [3.15.2] - 2026-11-10

### Fixed

- The "watch a movie" buttons showed raw `<b>` tags and a crammed row of
  times. Each button is now a plain "🎬 movie name", while the update details
  stay in the message above.
- Update cards inside a digest are tighter: the movie heading, then its facts
  with one line each, and one clear blank line between cards.
- Showtime lists use one separator and keep every time in the right order.
- The digest header puts the page number on its own line, and the footer copy
  is shorter.

## [3.15.1] - 2026-11-09

### Fixed

- The environment loader still defaulted to `auto`, so 3.15.0 kept trying rich
  messages. `classic` is now the real default unless `UI_RENDERER` says
  otherwise.

## [3.15.0] - 2026-11-09

### Added

- A discovery alert with more updates than fit one card is now split into
  numbered pages ("part 1 of 3") instead of showing "and N more". Every update
  is visible, and each page's "watch a movie" button lists only its own films.

### Fixed

- Screens no longer show raw HTML tags or `<br>` separators on Telegram clients
  that cannot render Bot API rich messages. The classic HTML renderer is now
  the default; rich messages remain available with `UI_RENDERER=auto` or
  `rich`.

## [3.14.1] - 2026-11-09

### Changed

- Foreign films keep their English name in the Arabic interface. Only films
  whose original language is Arabic get an Arabic title; the synopsis stays
  translated either way. Older cached titles are refetched once.

## [3.14.0] - 2026-11-09

### Added

- A fifth per-watch alert mode, "when a new showtime appears". It fires only
  when a new time is added to a day that is already on sale, without also
  reporting a whole new day or a new free seat.

### Changed

- The three situations now each have their own mode and wording:
  - **Seats** - the show is already on sale and more seats became free.
  - **New showtime** - a new time appeared on a day already on sale.
  - **Booking opened** - a listed show became bookable.
  - **New day** - a whole new day opened for booking.
- Seat alerts are titled "seats are available" instead of "seats came back",
  because they also cover an increase on a show that was already live.
- The seat threshold is only shown for the "all" and "seats" modes, where it
  actually applies.
- Old watches keep working unchanged: "booking opened" still includes a newly
  opened day.

## [3.13.0] - 2026-11-09

### Changed

- The hall-type filter is gone from Settings. Movie and showtime alerts now
  cover every hall (Standard, MAX, IMAX, GOLD and so on) for the branches and
  types the user chose. An older version's hall value is ignored immediately
  and cleared the next time any preference is saved.

## [3.12.2] - 2026-11-09

### Fixed

- A watch on a movie no longer hides the discovery "booking just opened"
  card. The watch's per-movie endpoint can mark a session as live before the
  cinema overview calls it bookable, so the watcher may have nothing to send;
  the discovery card is now always delivered for that signal.

## [3.12.1] - 2026-11-09

### Changed

- Showtimes in the small hours (00:00–05:59) now carry an explicit "after
  midnight" marker next to the time, so "Wednesday 12:45 AM" is clearly the
  late-night session the cinema lists under Wednesday instead of looking like
  the next calendar day.

## [3.12.0] - 2026-11-09

### Changed

- Movie and showtime alerts are now enabled automatically for every new user
  once onboarding finishes, instead of waiting for them to toggle it on in
  Settings. Anyone can still turn it off, and an existing choice is never
  overwritten.

## [3.11.3] - 2026-11-09

### Changed

- Raised the discovery caps to a generous but bounded safety net: 100 messages
  per user per day overall, and 50 per cinema, so every update gets through
  without letting one chain flood a chat.

## [3.11.2] - 2026-11-09

### Changed

- Raised the per-cinema daily discovery share from 10 to 15 messages per user,
  so busier cinemas have more room while still never being able to starve the
  others.

## [3.11.1] - 2026-11-09

### Fixed

- Discovery alerts now reserve a daily share per cinema: one chatty chain can
  no longer use the whole allowance before VOX and Premiere are reached. Each
  provider is capped at ten messages per user per day (`DISCOVERY_PROVIDER_CAP`),
  inside the overall thirty-message daily limit.

## [3.11.0] - 2026-11-09

### Changed

- Trailer buttons now normalise every link to a plain YouTube watch URL, so a
  tap hands off to the YouTube app instead of the in-app web player.
- Refreshed the emoji across the bot's buttons for a cleaner, more consistent
  look, while keeping the fact icons (movie, branch, date, time, seats) stable.

## [3.10.0] - 2026-11-09

### Added

- The admin panel (`/admin`) now draws a small seven-day bar chart for alerts,
  active watches and active users, so growth and busy days are visible at a
  glance instead of as a single number.

## [3.9.2] - 2026-11-09

### Fixed

- Discovery alerts no longer let Renaissance updates use the whole daily
  allowance before VOX and Premiere are reached. The per-user daily cap is now
  30 messages, and branch cards are sent in rounds across cinemas, starting
  with the cinema that has sent the fewest messages that day.

## [3.9.1] - 2026-11-09

### Changed

- Every line inside a card now has a blank line after it, and update cards in a
  digest are pushed further apart, so nothing reads as one dense paragraph.
  The shared divider is also a little longer, giving every title a clearer
  visual rule.

## [3.9.0] - 2026-11-09

### Added

- Booking alerts now state the day the booking opened, alongside the screening
  day, so a late alert never looks like it just happened.

### Changed

- Discovery digests are now a stack of airy update cards instead of dense
  bullet lines. Each card gives the movie its own title line, then the opened
  day, screening day, showtimes and format below, with blank lines between
  cards so the whole digest is easy to scan on a phone.

## [3.8.0] - 2026-11-09

### Changed

- Every message and screen now leaves two blank lines between sections, so
  titles, facts, availability, warnings and footers read as distinct blocks
  instead of one dense wall of text. Related lines inside a section keep their
  single line breaks.

## [3.7.15] - 2026-11-09

### Removed

- Quiet hours are gone completely: the Settings button and screen, the per-user
  start/end hours, the "watch alerts respect quiet hours" toggle, the
  `QUIET_START` / `QUIET_END` configuration, and the send-time check for both
  watch and discovery alerts. Alerts now arrive whenever an event is detected.

## [3.7.14] - 2026-11-09

### Added

- Watch alerts and reminders ("booking just opened", seats available, new date
  and new showtime) now arrive as photo cards with the movie's poster, the same
  way discovery cards do. Watches created before artwork was stored resolve the
  poster from TMDB on their next alert and keep it for later messages.

### Fixed

- Watch-alert captions are trimmed to stay under Telegram's 1024-character photo
  limit, so a long card still arrives as a photo instead of falling back to
  plain text.

## [3.7.13] - 2026-11-09

### Changed

- Unbookable future dates now skip the slow far-date band. When a branch lists
  sessions but the booking link is still missing, the date is polled every
  ~90 seconds instead of 3-5 minutes, and the 10-second opening burst now
  applies before the far-date rule. Discovery also rescans those dates first,
  while keeping one slot per pass for fully bookable dates.
- The expected opening time is now built from the configured timezone, so the
  burst window starts at local midnight rather than UTC midnight.
- Available seat counts appear on new-date and new-showtime watch alerts and on
  discovery cards whenever the provider exposes them. Cards that cover several
  showtimes label the count as the earliest show.

### Fixed

- The scheduler no longer forgets a target's expected opening time or booking
  state after its first run, so a booking opening is detected at the fast
  cadence throughout the whole waiting period.

### Added

- Background database maintenance every six hours: per-user discovery alert
  counters older than 30 days are pruned, the WAL is checkpointed, and a full
  `VACUUM` runs at most once a week (tracked in `bot_meta`, so restarts do not
  retrigger it). All values are configurable.

### Tests

- Added regressions for the faster far-date cadence, the opening burst on far
  dates, the local-midnight opening time, unbookable-date scan priority,
  database maintenance and the new seat lines in both languages.

## [3.7.12] - 2026-11-09

### Fixed

- A pre-sale session can be listed for days as a grey, unbookable placeholder
  and only later gain a real booking link. Until now that moment changed no
  movie, date or showtime key, so discovery and the watcher both missed it and
  Cinema Radar stayed silent while other trackers alerted. Both now treat "the
  booking link appeared" as a booking-open event: discovery sends one grouped
  "Booking just opened" card per film and day, and a watch on that session
  alerts immediately, even when the status is still sold out.
- Subscribers who asked for new showtimes also receive the booking-open card,
  and the event is deduplicated under the same key as the original opening.
- Upgrading is quiet: a branch or date whose booking state was never recorded
  is silently baselined on its first scan instead of alerting for every session
  that is already on sale.

### Changed

- Fewer pointless database writes: watch states and all-dates baselines are
  only written when their status or seat count actually changed.
- Removed the unused per-provider language context.

### Tests

- Added regressions for a booking link appearing on a showtime and on a
  movie-wide watch, the grouped discovery event firing once, the silent
  baseline of pre-3.7.12 state, and the new card copy in both languages.

## [3.7.11] - 2026-11-08

### Changed

- Film and showtime alerts are easier to read: the headline, the film, the
  details (cinema, date, time and format, seats) and the closing line now sit
  in separate blocks with a blank line between them, and every fact has its own
  line instead of being stacked under the previous one. Applied to both
  languages, including the watch reminder.

### Fixed

- When an alert covers several showtimes of the same film at one cinema, the
  card no longer links to one specific session. Its button opens the film's
  page so the reader can pick the showtime themselves; alerts about a single
  session keep the exact booking link. Discovery cards follow the same rule,
  and a multi-film digest still opens the cinema page.

### Tests

- Added regressions for the movie-page link on multi-showtime watch and
  discovery alerts, the exact session link on single-showtime alerts, and the
  blank-line layout of the new cards.

## [3.7.10] - 2026-11-08

### Fixed

- Discovery no longer sends a burst of near-identical cards for the same film
  at the same cinema. Cinemas publish a new booking day in waves (a partial
  schedule first, the full one later), and every wave used to produce another
  "new showtimes" alert minutes after the previous one. A movie's schedule
  updates at one branch are now announced at most once per
  `DISCOVERY_MOVIE_COOLDOWN` (six hours by default); the suppressed waves are
  still recorded, so they are not announced late, and a different film at that
  cinema alerts normally.
- Each branch state now stores the last announcement time per movie, persisted
  with the existing `known_state` payload, and prunes it once the window ends.

### Tests

- Added a regression that schedule waves for one movie/cinema stay quiet, a
  different movie still alerts, and the first genuinely new session after the
  window alerts again.

## [3.7.9] - 2026-11-08

### Changed

- The watcher now re-reads each branch's date list every five minutes instead
  of twenty, so a newly opened booking day reaches new-day watches within a few
  minutes of appearing on the cinema site.
- Updated the `ALL_DATES_REFRESH` default and example value from `1200` to
  `300`, plus the technical documentation.

### Tests

- Added a regression that a new date is detected just past the five-minute
  refresh window, not only after the old twenty minutes.

## [3.7.8] - 2026-11-08

### Changed

- The homepage summary now accounts for the watch's alert mode.  A movie
  watched for new booking days says "we'll message you as soon as a new day
  opens for booking" instead of implying it follows every available day.
- The dashboard passes the watch's `alert_mode` to the summary renderer.

### Tests

- Added Arabic and English coverage for the new-date wording, including that
  it no longer mentions "all available days".

## [3.7.7] - 2026-11-08

### Changed

- The homepage summary no longer starts with a vague "nearest showtime"
  label.  It now states what the watch actually covers (nearest single show,
  every show that day, or all available days), followed by the movie and
  cinema on their own lines.
- A watch that already covers every date no longer repeats "all available
  days" twice on the same card.

### Tests

- Added coverage for all three dashboard scopes and for the removed duplicate
  wording.

## [3.7.6] - 2026-11-08

### Changed

- Discovery now gives each branch a fresh pass every three minutes instead of
  five, with a smaller 10% jitter, so a new listing or showtime reaches
  subscribers sooner.
- The discovery loop wakes within ten seconds of a branch becoming due instead
  of thirty.
- Cache-only confirmation no longer waits three seconds before publishing: the
  delay now applies only when `DISCOVERY_CONFIRM_NETWORK=true`.
- Movie details for a batch are fetched concurrently, one page per distinct
  film, so a digest is not delayed by one detail request at a time.

### Tests

- Added coverage for the immediate cache-only confirmation and for concurrent,
  deduplicated detail enrichment.

## [3.7.5] - 2026-11-08

### Changed

- A discovery digest that covers more than one movie now uses the Cinema
  Radar logo as its card artwork instead of the first film's poster.  One
  poster on a several-film card made the alert look like it was only about
  that film and distracted from the rest.
- Several updates about the same movie still show that movie's poster, since
  the artwork is accurate there.

### Tests

- Added coverage for the digest artwork choice and for uploading the bundled
  logo from disk.

## [3.7.4] - 2026-11-08

### Changed

- Discovery alerts now name the screen format (IMAX, MAX, 4DX, ...) next to
  the date, both in a single update card and in every digest line.
- Digest lines lead with the movie title in bold, then the update, the day and
  the format, so a wrapped line still reads in the right order.
- The digest header splits the update count and the cinema/branch onto two
  lines instead of one crowded line.

### Tests

- Added coverage for the format label in digest lines and update cards.

## [3.7.3] - 2026-11-07

### Fixed

- The new-day movie picker now lists every movie with a bookable date at the
  branch, including pre-sale titles such as *Dune: Part Three* and *Avengers:
  Doomsday* that only open weeks later.
- Back from a new-day confirmation returns to the movie picker instead of a
  showtime screen that no longer exists.
- Converting an every-date watch to a new-day watch now finds it even when it
  was created with a format filter, and clears that filter so new dates are not
  missed.
- Reactivating an inactive every-date watch counts against the watch limit and
  shows the normal limit screen instead of exceeding it.

### Tests

- Added parser, conversion and limit-guard regressions for the new-day flow.

## [3.7.2] - 2026-11-07

### Changed

- Seat alerts end with one line instead of two, and every alert keeps the same
  shape: title, movie, cinema/branch, date and time, then one closing line.
- The support screen and the manual-payment screen are shorter and repeat only
  what the user needs to act.
- The feedback prompt no longer repeats the same closing line on two screens.

## [3.7.1] - 2026-11-07

### Changed

- Settings is split into three labelled sections — **Alerts**, **Movie
  filters** and **General** — each with a one-line explanation, in both
  languages.
- The settings keyboard repeats the same section labels so the controls are
  grouped the same way as the text.

## [3.7.0] - 2026-11-07

### Changed

- The main menu now shows **Help** instead of a second search entry. Search is
  still available inside **Add a watch** and from `/search`.
- The add flow counts four steps everywhere: branch, date, movie and showtime.
  The seat picker and confirmation screens no longer show a progress bar, and
  the new-day flow goes straight from the movie to the confirmation.
- The showtime screen lists the screenings first, then groups **All showtimes
  that day** and **Every available date** together, with **Movie info** on its
  own row.
- Watch settings is now compact: one **Alert type** button opens a dedicated
  screen that explains each type in one line. Alert names use the clearer
  "When …" phrasing in both languages.
- The watch list fits each watch into three lines and drops the divider between
  rows.
- Settings copy is grouped into alerts, movie-alert filters and general
  sections. Empty, error and onboarding screens are shorter.
- The dashboard and help copy are tighter, and the watch limit only appears
  once the user actually reaches it.

### Tests

- Updated the pinned keyboard contracts for the Help entry, the compact watch
  settings screen and the new alert-type screen.

## [3.6.2] - 2026-11-07

### Fixed

- Creating a **🆕 New day only** watch now converts an existing every-date
  watch before the watch-limit check. A user who is already at their limit no
  longer gets a false "limit reached" error when the watch to convert is
  already theirs.
- Watch settings rejects the **🆕 New day only** mode for showtime or single-day
  watches instead of silently switching all of their alerts off.

## [3.6.1] - 2026-11-07

### Fixed

- A new-day watch no longer shows a seat threshold in the watch list or watch
  settings, and its settings screen hides the seat-count button. That mode
  never sends seat alerts, so the control was misleading.
- Converting an existing watch to **🆕 New day only** (from the add flow or from
  watch settings) now clears any snooze, so the first new-day alert is not
  delayed by a snooze set for the previous alert type.

## [3.6.0] - 2026-11-07

### Added

- A **🆕 Watch a new day open** button at the end of the date list in the
  add-watch flow. Pick the movie once and Cinema Radar alerts you the moment the
  cinema puts a new day on sale — even when every date currently listed is full.
  This covers cases such as a Thursday opening after the listed days through
  Wednesday are sold out.
- The watch is stored as an open-ended every-date watch with
  `alert_mode="new_date"` and only sends the new-date alert; it never expires
  until you stop it.
- If an every-date watch for the same movie and branch already exists, adding a
  new-day watch converts it instead of rejecting it. Expired rows are
  reactivated and their silent baseline is rebuilt.

### Changed

- Watch settings shows the **🆕 New day only** mode button for every-date
  watches; switching to it clears the automatic expiry.
- The new-day option is hidden in the all-cinemas flow, which keeps its
  existing "watch every available date" button on the showtime screen.

## [3.5.0] - 2026-11-07

### Added

- The "watch active" card now shows the current seat availability for the
  movie or showtime you just added, and says that monitoring continues for new
  seats and newly opened bookings. The handler re-reads that day with a forced
  refresh and falls back to the snapshot collected during the flow if the
  cinema is unreachable.

### Changed

- Faster polling: screenings today and tomorrow use a 30 s fast lane
  (`POLL_SOON`, `POLL_SOON_DAYS`), open/waiting dropped to 45 s, sold out to
  60 s, far dates to 180–300 s, the opening burst to 10 s, and the watcher
  reconciliation sweep to 60 s.
- Discovery now runs every 5 minutes instead of 8 (`DISCOVERY_INTERVAL=300`).

## [3.4.0] - 2026-11-07

### Added

- Discovery now reads future day pages, so a screening that is only listed on a
  later date (VOX pre-sales such as the 18 December `Avengers: Doomsday`
  Infinity Vision shows) can trigger `NEW_MOVIE`, `NEW_DATE_OPENED` and
  `NEW_SHOWTIMES` alerts. It rotates a bounded number of dates per branch
  (`DISCOVERY_FUTURE_DATES`, default 2), and dates that predate the feature are
  recorded as a silent baseline so nobody receives a backlog of old pre-sales.

### Fixed

- A format-filtered subscription (`MAX`, `IMAX`, ...) now matches any session
  in the event, not only the earliest one. A MAX subscriber is no longer
  skipped when the same event also has an earlier Standard screening, and the
  alert links to the matching session.
- A watch in one format no longer hides a discovery alert for a different
  format.

## [3.3.2] - 2026-11-07

### Fixed

- `/grant` and `/revoke` without a numeric id no longer fail with "A small
  hiccup": the usage line escaped its `<telegram_id>` placeholder, so Telegram
  rejected the message as invalid HTML. `/imax` had the same problem with its
  placeholders.

## [3.3.1] - 2026-11-07

### Changed

- The admin's donation notification shows the donor's name, Telegram username
  (when set), and numeric Telegram ID instead of only the numeric ID.

## [3.3.0] - 2026-11-07

### Added

- Manual support now accepts a **Vodafone Cash** and an **InstaPay** account,
  configured separately with `DONATION_VODAFONE` / `DONATION_INSTAPAY` (both
  fall back to `DONATION_PHONE`).
- Users can donate **more than once**. Each proof is forwarded to the admin;
  approving it keeps the 10-watch supporter limit, and the admin sees when a
  donation comes from an existing supporter.
- Proof can be a photo, an image sent as a document, or a transaction ID.
  Documents are forwarded to the admin as documents instead of being dropped.

## [3.2.2] - 2026-11-07

### Fixed

- A watch created from the add-watch flow now keeps the cinema the user picked.
  Premiere and Renaissance choices used to be saved as VOX, so the watcher asked
  VOX about foreign branch ids and the watch never worked.
- A missing branch or date (HTTP 404/410) is no longer reported as a cinema
  outage: it does not page the admin, open the circuit breaker, or slow down
  every other target. The admin alert now counts the watches on the failing
  target instead of the whole scheduler.

## [3.2.1] - 2026-11-07

### Fixed

- Messages sent while the bot is restarting (for example `/start` during a
  deploy) are no longer discarded. Polling keeps pending updates and answers
  them as soon as it resumes.

## [3.2.0] - 2026-11-07

### Added

- Discovery alerts now have a one-tap undo: stopping movie alerts shows what was
  switched off and offers **Turn alerts back on** right away.
- Settings, `/help` and onboarding explain how to turn movie and showtime
  alerts on, and Settings shows a hint while they are off.

### Changed

- The quick watch from a discovery alert now follows the whole movie on that
  day (every showtime and hall) instead of one screening, so a later seat
  return or a new slot is not missed.
- Editing branch, type or hall filters no longer opts a user into discovery
  alerts; only the explicit toggle does. Filters chosen while it was off are
  remembered.
- Discovery skips an event when an active watch already covers the same
  branch, movie and date with a mode that would deliver it, removing the
  near-duplicate message the watcher and discovery used to send together.
- A digest shows at most 12 updates and a showtime line at most 6 times, with
  the rest summarised, so a long batch cannot exceed Telegram's caption limit.
- Renaissance movie and branch links now open in the reader's language.

### Fixed

- An expired discovery alert now says the alert is old instead of showing a
  generic error.
- The settings toggle is named **Movie and showtime alerts**, matching the
  dates and showtimes it actually covers.

## [3.1.0] - 2026-11-06

### Added

- Discovery alerts now carry a link button next to "watch" and "stop":
  a single-movie alert opens that movie's public page at VOX, Renaissance or
  Premiere, while a multi-movie digest opens the branch/cinema page. The links
  are built locally from data already on hand and are never fetched by the bot.

## [3.0.0] - 2026-11-06

### Added

- **Premiere Cinemas** is now a third cinema: Nile Cinema, Premiere Plaza,
  Galaxy elManial, Premiere Point90 and Cima Arkan. Showtimes come from
  Premiere's own public JSON API, including after-midnight sessions and the
  exact experience names it sells (`PREMIUM`, `LUXE`, `CineComfort`, `Plus`,
  `MAX`, `MX4D`, `Standard`).
- Premiere appears in the cinema picker, all-cinemas watches, discovery,
  coming-soon dates, search, format filters, alerts and onboarding.
- Coming-soon titles from Premiere start their date picker at the first
  screening day supplied by the API, not the marketing release date.
- `PROVIDERS` now defaults to `vox,renaissance,premiere`. A pinned deployment
  value must include `premiere` to enable the new cinema.
- New settings: `PREMIERE_BASE_URL`, `PREMIERE_API_URL`,
  `PREMIERE_TOKEN_TTL`, `PREMIERE_SHOWTIMES_TTL` and `PREMIERE_SNAPSHOT_TTL`.

### Changed

- The provider contract gained `showtimes_per_movie`. For Premiere one
  movie+date request covers all five branches, so requests are coalesced and
  cached per movie and day instead of per branch. Discovery shares a daily
  snapshot so five branch overviews cost one batch rather than five times the
  traffic.
- `HttpClient.get()` accepts per-request headers, used for the bearer token and
  the API's `Accept` header.

### Notes

- Premiere publishes no seat counts and no sold-out flag, so its sessions are
  listed as available and watch alerts fire on new sessions rather than a
  freed-seat total.
- If Premiere ever returns encrypted responses, the provider stops and alerts
  the admin once instead of reporting empty showtimes.
- The Fly deployment moved from `cdg` (Paris) to `fra` (Frankfurt): Premiere's
  Cloudflare edge returns `403` to the Paris address range. The SQLite volume
  was restored from a consistent backup, and the old `cinema_data` volume is
  left in `cdg` as a rollback copy.

## [2.8.4] - 2026-11-06

### Changed

- Rewrote every user-facing screen in Egyptian Arabic and American English with
  a consistent editorial layout: emoji and bold title, divider, short separated
  blocks, and a human closing line. This covers onboarding, the dashboard,
  adding a watch, the watch list and its settings, alerts, settings, support,
  feedback, admin screens and error messages.
- Moved the last hardcoded Arabic labels into the language catalogs: donation
  amounts, approve/reject, feedback categories, the all-dates label, and the
  custom-amount prompt and below-minimum warning. English screens no longer fall
  back to Arabic text.
- Tightened the visual style: emoji now appear only in titles, buttons and list
  items, cards use a lighter divider, and every screen closes with one short
  line. The Egyptian dialect was softened in alerts and support messages.

## [2.8.3] - 2026-11-06

### Changed

- The watcher no longer rescans and rewrites the whole watch table on every
  one-second tick. Reconciliation, expiry sweeps and retention cleanup now run
  at most once per `WATCHER_SYNC_INTERVAL` (120 seconds by default); newly
  created watches are still scheduled immediately.
- Discovery broadcasts are isolated per subscriber: a broken or unexpected row
  is logged and skipped instead of stopping delivery for everyone else.
- Branch date caches and discovery scheduling keys are scoped by provider, so
  two cinemas that share a branch id can never read each other's data.

### Performance

- Added a partial index for snoozed watches and an index on discovery action
  timestamps to keep the maintenance queries cheap as data grows.

## [2.8.2] - 2026-11-06

### Fixed

- Discovery alerts that bundle several updates now list every one of them. The
  digest no longer stops at six lines with an "and N more updates" note, and
  each line carries a small icon for its type (released, new movie, new date or
  new showtimes).
- The "watch a movie" button on a discovery alert works again. It now asks which
  movie you mean and shows one button per movie from that alert; the watch is
  created from the alert data with no extra cinema request, so an upstream
  hiccup can no longer turn the button into an error.
- The alert now stores the Telegram user id with its action, so the person who
  received the alert is recognised when they tap its buttons.

## [2.8.1] - 2026-11-06

### Fixed

- The add-watch date picker no longer offers days before a coming-soon movie is
  out. When the search matches a title on the coming-soon page, the date list
  starts at the first screening day any cinema publishes for it (Dune: Part
  Three, for example, now starts on 17 December instead of today). The Arabic
  title bridge works here too, so an Arabic search gets the same trimming.

## [2.8.0] - 2026-11-05

### Added

- Arabic movie names in alerts and cards: watch alerts, reminders, discovery
  cards and the public channel now use the Arabic TMDB title and overview when
  the reader's interface is Arabic. Matching still runs in English, so IMAX
  detection, dedupe and provider titles are unchanged, and any lookup failure
  silently keeps the provider copy.
- Arabic-name search: typing an Arabic movie name finds the English title that
  the cinema actually lists. TMDB is only consulted when the query contains
  Arabic letters, and its suggestions are re-ranked against real listings.

### Changed

- The format filter only offers formats the selected cinemas actually sell, and
  changing branches clears a filter the new selection cannot serve.
- Format buttons are laid out two per row, with an explicit all-formats row.

## [2.7.3] - 2026-11-05

### Fixed

- VOX requests failed with `curl: (92) HTTP/2 stream 1 reset by server`. The VOX
  edge resets any request whose User-Agent contains an email address, a URL or
  the word "bot", and the transparent UA from 2.7.0 contained all three. Cinema
  requests now use a browser-shaped UA ending in `CinemaRadar/<version>`, while
  the contact address travels in the standard `From`, `X-Bot-Name` and
  `X-Bot-Contact` headers. TMDB keeps the fully identified bot UA.
- An unsafe `HTTP_USER_AGENT` override (one containing an email, a URL or "bot")
  is replaced with the safe default instead of breaking every poll.
- An HTTP/2 stream reset now retries once over HTTP/1.1 with a fresh session, so
  a single edge quirk does not open the circuit breaker.

### Changed

- A first upstream failure is reported as "temporary problem with …" instead of
  "… is down". Only a tripped circuit breaker sends the outage wording and says
  that alerts are paused, which matches what the bot actually does.
- Outage and recovery admin alerts name the correct provider (`VOX` or
  `Renaissance`), use explicit RTL marks and blank lines between blocks, and
  truncate long transport errors.
- Discovery no longer sends a second raw-error alert for transport failures that
  the shared HTTP layer already reported.

## [2.7.2] - 2026-11-05

### Changed

- Arabic discovery cards now use explicit RTL marks on every line, with Latin
  branch names and showtimes wrapped in LTR isolates. This keeps Arabic words
  from being re-ordered around English names and digits.
- The copy is more colloquial Egyptian Arabic and every block (title, poster
  details, cinema, date, showtimes, call to action) is separated by a blank line
  so the card is easier to scan.
- English cards follow the same airy layout.

## [2.7.1] - 2026-11-05

### Changed

- Discovery alerts are redesigned as a readable card: a TMDB poster, the movie
  title, the cinema brand and branch on one line, the date, the showtimes and a
  short call to action. The same layout is used for new movies, new dates and
  released upcoming movies, and in the public channel.
- Discovery alerts now resolve their poster through the same cached TMDB service
  as watch alerts, so they never fall back to cinema-scraped artwork.
- The discovery buttons now carry the bell icons used elsewhere in the bot.

## [2.7.0] - 2026-11-05

### Added

- Explicit first-run consent. Nothing is written to the database until the user
  taps **I agree**; choosing a language keeps the choice in memory only. The
  consent screen lists what is stored, why, how long it is kept, how to erase it
  with `/delete_me`, and the contact address. Declining stores nothing. Bumping
  `consent.CONSENT_VERSION` asks everyone to consent again.
- TMDB poster artwork. Cinema-scraped image URLs are no longer stored, cached or
  sent; movie cards and alerts use TMDB-hosted posters when `TMDB_READ_TOKEN` is
  configured, and fall back to text-only cards otherwise. TMDB attribution is
  shown in `/privacy` and the consent screen.
- The bot is now documented and operated as a public bot for everyone, not a
  private circle.

### Changed

- Every upstream request now sends a transparent User-Agent:
  `CinemaRadarBot/<version> (+https://t.me/RadarElCinemaBot; contact:
  zyad.waleed.sec@gmail.com)`. TMDB requests use the same value.
- Existing watches with stored VOX or Renaissance poster URLs are cleared on
  startup; they keep working text-only.

## [2.6.0] - 2026-11-05

### Added

- Watches can now require a minimum number of free seats. The add flow asks
  "how many seats?" as step 5 of 6 with quick buttons **1–4** and a
  **custom number** option (1–10). Seat alerts only fire when a showtime has at
  least that many seats free; an unknown count still alerts so nothing is
  missed. Movie and all-dates watches apply the requirement per showtime.
- The seat requirement can be changed later from **Manage watch**, and is shown
  on the watch list and watch settings screen.
- Feedback sent to the admin now shows the sender's `@username`, then their
  first name, then the Telegram ID, with the ID kept in a small reference line.

## [2.5.2] - 2026-11-05

### Added

- [`DEPLOY.md`](DEPLOY.md): a step-by-step Fly.io deployment guide (Docker
  image, volume, secrets, logs, troubleshooting).

### Changed

- Polish pass across every screen: Arabic now uses proper dual and plural forms
  ("مراقبتين", "5 فروع", "4 كراسي", "3 أفلام"), duplicated emojis are gone,
  alert headers are distinct, and freshness/empty-state copy reads more
  naturally. The English catalog received the same fixes.
- Rich messages now follow the selected language direction, so English screens
  are no longer forced right-to-left.
- Morning/evening copy spells out "5 مساءً" / "8 صباحاً" instead of abbreviating
  the period, and the custom quiet-hours prompt matches it.
- `fly.toml` now sets `HTTP_IMPERSONATE=chrome124`, matching `.env`, so VOX
  requests no longer time out on the deployed bot.
- The Docker image is slimmer: runtime dependencies only, no apt packages, no
  `EXPOSE`/health check (the bot is a long-polling worker with no HTTP server).
- Ruff configuration moved to `ruff.toml` so a bare `pyproject.toml` can never
  push Fly.io into its buildpack path again.
- `fly.toml` pins the app to one worker machine with a `/data` volume and a
  20-second shutdown timeout. The VM uses **1 GB** of RAM: 256 MB and 512 MB are
  OOM-killed while scraping.

## [2.5.1] - 2026-11-05

### Fixed

- The morning/evening buttons are now hidden when a period has no shows, and
  the split hour in the copy follows `MORNING_END_HOUR` ("before 5 PM" by
  default).
- The leftover `movie_waits` table from the removed `/wait` feature is dropped
  on startup.

## [2.5.0] - 2026-11-05

### Added

- **Cross-cinema window watch**: the cinema picker now offers `🌍 All cinemas`.
  Pick a movie, then a day, then Morning (before 5 PM) or Evening (from 5 PM),
  and the bot watches every show in that period across all VOX and Renaissance
  branches as one logical watch (`MORNING_END_HOUR` sets the split).

### Removed

- The `/wait <movie>` command and the "wait in all cinemas" buttons; the
  all-cinemas option in the picker replaces them.

## [2.4.0] - 2026-11-04

### Added

- **Movie waits** (`/wait <movie>`): tell the bot a title you're waiting for
  and it messages you once the movie becomes bookable at any cinema — now
  showing or opened for pre-booking. The search screens also offer a
  "wait in all cinemas" button next to "search again".
- Waits match Arabic transliterations and partial English titles (for example
  `افنجرز` → `Avengers: Doomsday`) and are one-shot: after the alert they
  deactivate.
- The limit reuses the normal watch limit (2 free / 10 supporter).

## [2.3.0] - 2026-11-04

### Added

- **Renaissance pre-book dates**: Coming Soon titles that are already bookable
  (for example `Avengers: Doomsday` and `Dune: Part Three` in December) now
  appear in the date picker. The branch page only exposes a ten-day strip, so
  the provider scans the coming-soon movie pages for their bookable dates and
  merges them into the branch list.
- `PREBOOK_DATES_TTL` (default 3 h) and `PREBOOK_DATES_MAX_DAYS` (default 120)
  control how often the scan runs and how far ahead it looks.

## [2.2.0] - 2026-11-04

### Added

- **Multi-cinema support**: VOX and Renaissance run together in one bot. A
  cinema picker (`🎬`) opens before the add/search flow whenever more than one
  provider is enabled, and branch filters are scoped per cinema.
- `PROVIDERS=vox,renaissance` (comma-separated) chooses the enabled cinemas;
  both are on by default. `PROVIDER` is kept for backward-compat as the
  fallback brand in single-cinema mode.
- Discovery now runs per provider (branches, Coming Soon and state are keyed
  per cinema), and `/status` shows one section per enabled cinema plus the
  shared circuit breaker.
- Alerts, reminders and watch cards carry the cinema name (`(فوكس)` /
  `(VOX)`, `(رينيسانس)` / `(Renaissance)`), including seats-back alerts that
  are status-based for Renaissance.

### Changed

- Deep links now accept `?start=b<provider>_<branch>`; legacy `?start=b<branch>`
  links still work and default to VOX.
- Existing branch filters are migrated once from plain ids to `vox:<id>` keys.

## [2.1.0] - 2026-11-04

### Added

- **Renaissance Cinemas Egypt provider**: branches, dates, movies, showtimes,
  movie details and Coming Soon, all parsed from the public server-rendered
  pages.
- `PROVIDER=renaissance` switches the bot to Renaissance; `PROVIDER=vox`
  remains the default. `RENAISSANCE_BASE_URL` is configurable.
- The cinema name in onboarding, help, status, alerts and reason labels is now
  dynamic, so copy says `(فوكس)` / `(VOX)` or `(رينيسانس)` / `(Renaissance)`.
- DBOX, Balcone and Special formats are recognised by the filters.

### Notes

- Renaissance does not expose seat counts. Availability comes from the
  bookable/disabled markup, so seat-count alerts are status-based.
- The provider runs in single-provider mode for now; the cinema picker for
  using both providers in one bot is the next step.

## [2.0.1] - 2026-11-04

### Performance

- The showtimes page is parsed once per fetch instead of three times: the same
  `BeautifulSoup` tree is shared by `parse_showtimes`, `parse_movies` and
  `parse_dates`. Measured on a 155 KB page: **58.8 ms → 21.2 ms** per fetch.
- SQLite now uses a 20 MB page cache, memory temp storage and a 5 s busy
  timeout.
- The main menu callbacks acknowledge the tap before rendering, so slow menu
  builds no longer leave the button spinning.
- The add/search menus show a short loading screen while branches are fetched.

## [2.0.0] - 2026-11-04

### Added

- A shared visual system (`ui/theme.py`): a thin divider under titles, a
  progress bar (`▰▰▱ 2/5`), and one consistent emoji vocabulary across screens.
- Colored inline buttons: blue `primary` for the main action, green `success`
  for confirmations, red `danger` for destructive actions.
- Showtime buttons start with a status icon: `🟢` available, `🔴` sold out,
  `⚪` not on sale yet.
- Watch cards are separated by a divider, with one fact per line.
- Pagination is shown as a non-clickable `page X / Y` button between Previous
  and Next.
- The language picker shows `🇪🇬 العربية` and `🇺🇸 English`.
- Clearer empty states with a large emoji, a short reason and a primary action.
- A unified footer `🎬 Cinema Radar · vX.Y.Z` on help, privacy, settings and the
  admin panel.

### Changed

- Every main screen follows the same rhythm: title → divider → short content →
  action hint, with generous blank lines.
- Rewrote the add-watch steps, alerts, watch list/settings, discovery messages,
  support and admin screens around the new visual system.
- Bumped the version to 2.0.0 because the interface is a visible, coordinated
  redesign rather than a small copy change.

## [1.1.6] - 2026-11-04

### Fixed

- Rich messages (the default renderer) now convert line breaks to `<br>`, so
  every screen keeps its paragraphs, bullets and spacing instead of collapsing
  into one dense block.

### Changed

- Rewrote the main screens — dashboard, add-watch steps, alerts, watch settings,
  help, privacy, support, settings and the admin panel — with one idea per line,
  blank-line sections and consistent separators.
- Privacy copy now states exactly what is stored (including donation notes and
  proof references) and that `/delete_me` clears the bot database, while
  messages already delivered in Telegram stay in the chat.

### Chore

- Removed the leftover test watch from the local database before launch.

## [1.1.5] - 2026-11-04

### Changed

- The cinema name is now always written in parentheses and localized:
  `(فوكس)` / `(فوكس سينما)` in Arabic, `(VOX)` / `(VOX Cinemas)` in English.
  This covers onboarding, help, privacy, status, reason labels, outage alerts
  and the technical place line.

## [1.1.4] - 2026-11-04

### Fixed

- A transient transport error no longer sends a false "VOX is down" alert when
  the retry succeeds. Failures are counted once per logical fetch, after the
  retries are exhausted.
- A transport error now drops the pooled HTTP session before the retry, so a
  stale keep-alive connection cannot make the next attempt fail too.
- curl_cffi timeouts are classified as timeouts instead of generic network
  errors in the admin alert.

### Changed

- Reworked the three welcome screens in both languages: shorter lines, one idea
  per line, and commands at the end of a line for a cleaner RTL layout.
- The outage alert now shows the last success time to the second, and a recovery
  under a minute no longer claims "1 minute".

## [1.1.3] - 2026-11-04

### Fixed

- A deep link (`?start=w…` / `?start=b…`) is no longer lost when a user has
  chosen a language but has not finished onboarding. It is parked and resumed
  when onboarding completes.
- The language picker is throttled to one message every 30 seconds per
  language-less account, closing the only path around the rate limiter.

### Changed

- `/start` and the Home button now greet the user by name, like the onboarding
  and the language picker.

### Docs

- Documented the required BotFather setup (Threaded Mode off) and corrected the
  README claim that every step is button-only.
- `DONATION_PHONE` is now documented as optional: leaving it empty hides the
  manual donation flow.
- Corrected stale references to the catalog module and to Arabic-only privacy
  and support copy.

## [1.1.2] - 2026-11-04

### Fixed

- The operator account now sees the first-run language picker on `/start` too.
  Previously the admin bypassed the gate entirely, so testing with the admin
  account made it look like the picker never appeared.
- Hidden admin commands (`/admin`, `/status`, `/grant`, `/revoke`, `/imax`) and
  donation decisions still work before the admin picks a language.

## [1.1.1] - 2026-11-04

### Changed

- After choosing a language from the first-run picker, the three welcome
  screens now always follow in the chosen language — including for accounts
  that completed onboarding before the picker existed.
- Quiet-hours presets, the quiet-hours header and the confirmation message now
  use readable 12-hour times with AM/PM (`11:00 م` / `11:00 PM`) instead of a
  bare 24-hour clock.

### Fixed

- The custom quiet-hours prompt and error now show both the 24-hour input and
  its 12-hour meaning, so the example is unambiguous.

## [1.1.0] - 2026-11-04

### Added

- **Official English interface.** Every screen, button, alert, error, help page
  and privacy page is available in American English, and the whole interface
  follows one switch.
- **Language picker before anything else.** A new user chooses Arabic or English
  first; existing users see the picker once on their next update. Deep links
  (`?start=b…`, `?start=w…`) are remembered and resumed after the choice.
- **Language switcher in Settings** and a `/language` command, so the choice can
  be changed at any time without losing watches or preferences.
- **Per-user language for background messages.** Alerts, reminders, expiry
  notices, discovery digests and supporter replies use the recipient's language;
  admin and system messages use the admin's own language (Arabic by default).
- **A single version source** (`version.py`) shown in `/help`, Settings, the
  admin panel and the startup log, plus this changelog and the `v1.1.0` tag.
- A bilingual language picker that leads with the Telegram app language when it
  can be detected.

### Changed

- `strings.py` is now a facade over `i18n/ar.py` and `i18n/en.py`; the Arabic
  copy and all call sites are unchanged.
- The stale-data note is rendered per request, so it follows the reader's
  language instead of the language the health loop happened to use.
- Telegram command menus are registered in both Arabic (default scope) and
  English (`language_code="en"`).

### Fixed

- Onboarding no longer starts in Arabic for a user who chose English.
- Admin notices produced by the HTTP client, discovery job, donations and
  feedback no longer depend on the language of the last handled update.

## [1.0.0] - 2026-11-01

### Added

- First public release: watch a showtime, a movie/day or every open day at a
  branch, with instant alerts when booking opens, seats return or new showtimes
  appear.
- Egyptian Arabic interface with inline buttons only.
- Optional discovery alerts for new movies, new dates and Coming Soon titles.
- Quiet hours, per-watch alert modes, hall and format filters.
- Search in Arabic or English, including common transliterations and typos.
- Movie cards with poster, duration, rating, language, synopsis and trailer.
- Privacy controls: `/privacy` and `/delete_me`.
- Free limit of 2 watches; 10 watches for supporters after a one-off 50 EGP
  donation approved by the admin.
- Low-volume VOX polling, circuit breaker and stale-data protection.

[Unreleased]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.7.0...HEAD
[5.7.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.6.1...v5.7.0
[5.6.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.6.0...v5.6.1
[5.6.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.5.5...v5.6.0
[5.5.5]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.5.4...v5.5.5
[5.5.4]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.5.3...v5.5.4
[5.5.3]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.5.2...v5.5.3
[5.5.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.5.1...v5.5.2
[5.5.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v5.5.0...v5.5.1
[3.6.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.6.1...v3.6.2
[3.6.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.6.0...v3.6.1
[3.6.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.5.0...v3.6.0
[3.5.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.4.0...v3.5.0
[3.4.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.3.2...v3.4.0
[3.3.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.3.1...v3.3.2
[3.3.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.3.0...v3.3.1
[3.3.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.2.2...v3.3.0
[3.2.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.2.1...v3.2.2
[3.2.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v3.0.0...v3.1.0
[2.8.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.8.0...v2.8.1
[2.8.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.7.3...v2.8.0
[2.7.3]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.7.2...v2.7.3
[2.7.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.7.1...v2.7.2
[2.7.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.5.2...v2.6.0
[2.5.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.5.1...v2.5.2
[2.5.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.4.0...v2.5.0
[2.4.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.0.1...v2.1.0
[2.0.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.6...v2.0.0
[1.1.6]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.5...v1.1.6
[1.1.5]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.4...v1.1.5
[1.1.4]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.3...v1.1.4
[1.1.3]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/zyadwaleedsec/cinema-radar/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/zyadwaleedsec/cinema-radar/releases/tag/v1.0.0
