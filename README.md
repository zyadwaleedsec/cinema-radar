<p align="center">
  <img src="assets/logo-4096.png" width="170" alt="Cinema Radar logo">
</p>

<h1 align="center">Cinema Radar</h1>

A Telegram bot that watches **VOX Cinemas** showtimes in Egypt for you.

Pick a branch, date, movie and showtime. Cinema Radar checks it quietly in the
background and messages you the moment booking opens — or when a sold-out show
frees up seats.

It is a **public bot**: anyone with the link can use it, no invitation or
allowlist is required. It is unofficial, free to use, and **never** books or
pays for you. Every alert includes a button that opens the cinema's own booking
page.

---

## What it does

- 🌍 **Arabic or English** — pick your language on first launch and change it
  anytime from Settings. Every screen, alert and error follows your choice.
- 🎯 **Watch one showtime, a whole movie/day, or every open day at a branch.**
- 🆕 **Watch the next day open** — if the day you want is not on sale yet, pick
  the movie once and get one alert when the cinema adds that new day. Perfect
  when every listed date is already full.
- 🪑 **Seat alerts without invented numbers** — VOX publishes a sold-out /
  available state, not a live count, so the bot alerts when a sold-out show
  becomes bookable again and never promises "N seats or more".
- 🎭 **Every format included** — IMAX, 4DX, VIP, MAX, DBOX, 3D and whatever the
  selected branch sells; alerts never skip a hall type.
- 🏢 **VOX only** — one `PROVIDERS=vox` setting drives the whole bot. The other
  provider modules are still shipped and can be re-enabled from that setting.
- 🔔 **Instant alerts** for a new day opening, a booking opening, a new
  showtime, or seats becoming available / coming back.
- ⚡ **Fast scans** — today and tomorrow are checked every 15 seconds, far
  dates every 35–50 seconds. The card you get when a watch is created shows
  what is bookable right then — with one exact booking button per usable show —
  and confirms that monitoring keeps running for new shows and bookings.
- 🔎 **Reopening a watch shows today's booking links.** Every watch detail
  screen starts with "available right now" and the same exact per-show buttons,
  checked across every branch for an all-cinemas follow. Sold-out and linkless
  shows never get a button, and all-days watches look at today only.
- 🌍 **All-branch watch** — pick a movie, a day and morning/evening, and watch
  every show in that period across every VOX branch at once.
- 🏙️ **Cairo two-branch shortcut** — see every movie playing at Almaza and
  Mall of Egypt in one list, with a clear warning when a film is only in one
  of the two branches, and a grouped new-day watch that covers both Cairo
  branches together.
- 🎬 **Follow a movie in every VOX branch** — one watch for every show of that
  film on every date, in every branch. A new showtime, a new day, booking
  opening or seats coming back all trigger an alert, and the follow uses a
  single watch slot.
- 🔔 **Only watch-based alerts** — no unsolicited movie or showtime messages.
  Every alert belongs to a watch you created.
- 🔎 **Search in Arabic or English**, typos included — an Arabic name finds the
  English title the cinema actually lists, and Arabic queries fall back to TMDB.
- 🎬 **Movie cards** with a TMDB poster, duration, rating, language, synopsis and
  trailer. Foreign films keep their English name; Arabic films and synopses use
  Arabic.
- 🌙 **Per-watch alert modes**, and a clean paged watch list.
- 🔐 **Privacy first** — an explicit consent screen appears before anything is
  stored, `/delete_me` clears the bot's data, no card details are requested and
  no phone number is ever required.
- ✨ **Polished screens** — clear dividers, status icons, progress bars and
  colored primary/confirm/delete actions.

The interface is fully bilingual — **Egyptian Arabic** (default) and **American
English**. Almost every step is an inline button; you only type a movie name when
searching. You choose the language before anything
else, and Settings (`/language`) changes it later.

> **Other providers:** Renaissance, Premiere and Scene remain implemented in
> `providers/` but are not enabled in production. Add their names to
> `PROVIDERS` to bring one back; no code change is required.

  Current release: **v5.7.0** - see [`CHANGELOG.md`](CHANGELOG.md).

---

## Limits and support

| | Free | Supporter |
| --- | --- | --- |
| Active watches | 2 | 10 |
| Alert speed | same | same |
| Price | 0 EGP | 50 EGP or more per donation |

Support is voluntary and **not a subscription**. You can donate once or more
than once; every approved donation keeps your supporter limit. Donate via
Vodafone Cash or InstaPay, send the screenshot (or transaction ID) inside the
bot, and the admin approves it manually. No Telegram Stars and no recurring
payments.

---

## Quick start

You need **Python 3.12** and a bot token from
[@BotFather](https://t.me/BotFather).

```bash
git clone https://github.com/zyadwaleedsec/cinema-radar.git
cd cinema-radar
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env             # Windows: copy .env.example .env
```

Open `.env` and set these values:

| Key | What to put |
| --- | --- |
| `BOT_TOKEN` | the token from @BotFather (required) |
| `ADMIN_ID` | your numeric Telegram id (from @userinfobot) |
| `DONATION_PHONE` | optional; shared Vodafone Cash / InstaPay number users see |
| `DONATION_VODAFONE` | optional; Vodafone Cash number (falls back to `DONATION_PHONE`) |
| `DONATION_INSTAPAY` | optional; InstaPay number or address (falls back to `DONATION_PHONE`) |
| `PROVIDERS` | comma-separated cinemas; production uses `vox` |
| `PROVIDER` | fallback brand for single-cinema mode |
| `TMDB_READ_TOKEN` | optional TMDB API read token; enables posters |

Without `ADMIN_ID`, admin commands and admin alerts stay disabled; without
`DONATION_PHONE` (or a method-specific override), the manual donation flow is
hidden.

Then run:

```bash
python -m main
```

That's it. The bot uses long polling, so you do not need a domain, webhook, open
port or TLS certificate.

### BotFather settings

Before the first run, open [@BotFather](https://t.me/BotFather) → your bot:

- **Bot Settings → Threaded Mode → off.** Leaving it on can group replies in
  unexpected ways in private chats.
- Leave group privacy as it is — the bot only needs private chats.
- Do not add commands manually: they are registered automatically at startup,
  in both Arabic and English.

> Want it online 24/7? See [`DEPLOY.md`](DEPLOY.md) for a step-by-step Fly.io
> deployment (Docker, volume, secrets, logs). For keeping it alive on your own
> laptop, see
> [`docs/TECHNICAL.md`](docs/TECHNICAL.md#deployment-on-a-local-laptop).

---

## Commands

| Command | For | What it does |
| --- | --- | --- |
| `/start` | everyone | Open the dashboard |
| `/add` | everyone | Add a watch, step by step |
| `/search` | everyone | Find a movie by name |
| `/watches` | everyone | Manage your watches |
| `/settings` | everyone | Language and data controls |
| `/language` | everyone | Switch between Arabic and English |
| `/help` | everyone | Help and disclaimer |
| `/privacy` | everyone | What is stored and how to delete it |
| `/delete_me` | everyone | Erase your data |
| `/cancel` | everyone | Cancel the current step |

Admins also get `/admin`, `/status`, `/grant`, `/revoke` and `/imax`. Those
commands never appear in the public menu.

---

## Documentation

| File | What is inside |
| --- | --- |
| [`DEPLOY.md`](DEPLOY.md) | Deploying online on Fly.io, step by step: Docker, volume, secrets, logs, troubleshooting |
| [`docs/TECHNICAL.md`](docs/TECHNICAL.md) | How it works: provider parsing, polling, cache, languages, versioning, full configuration, deployment, troubleshooting |
| [`docs/SPEC.md`](docs/SPEC.md) | Product specification and behaviour details |
| [`CHANGELOG.md`](CHANGELOG.md) | Every release, newest first |
| [`scripts/cli_test.py`](scripts/cli_test.py) | Live VOX smoke test |

---

## Privacy

Cinema Radar asks for **explicit consent before storing anything**. Once you
agree, it stores what it needs to run: your Telegram id, language and
preferences, your watches, your supporter flag, and any donation proof or
feedback you send. Declining leaves no row behind. It never asks for card or
bank details, never requires a phone number, and never logs in to the cinema
site.

Anything you type yourself in a donation note or feedback — including a phone
number or email — is stored exactly as you wrote it. `/delete_me` deletes every
row the bot stored; messages and photos already delivered in Telegram remain in
the chat.

`/privacy` explains this inside the bot; `/delete_me` erases the bot's data.

---

## Disclaimer

Cinema Radar is **not affiliated with, endorsed by or sponsored by VOX
Cinemas**. Showtime data can be delayed, incomplete or wrong — always confirm on
the cinema's official website. Booking, payment and tickets happen entirely on
the cinema's site.

The IMAX snapshot in `data/imax_films.json` is derived from Wikipedia and is
licensed **CC BY-SA 4.0**.

Movie posters are provided by **TMDB**. This product uses the TMDB API but is
not endorsed or certified by TMDB. Cinema-scraped poster URLs are not stored or
sent by the bot.

Contact: **zyad.waleed.sec@gmail.com** · Bot: **[@RadarElCinemaBot](https://t.me/RadarElCinemaBot)**.

---

## Terms of use of the source site

This project is an unofficial monitoring tool. You are responsible for checking
that automated access is acceptable under the cinema's terms of service before
running it, and for keeping the built-in rate limits in place rather than
raising them to scrape aggressively. If VOX asks you to stop, blocks the bot or
changes its terms, disable the provider by removing `vox` from `PROVIDERS` and
redeploying.

The bot reads public showtime pages only; it never logs in, books, or accesses
booking or seat-map pages, and it sends descriptive contact headers with each
request. Some sites reset plain TLS clients, so the HTTP client can present a
browser-like TLS fingerprint via `curl_cffi` for those public pages. If that is
not acceptable for a cinema, turn that provider off.
