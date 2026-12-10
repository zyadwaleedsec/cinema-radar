# Deploying Cinema Radar on Fly.io

This guide deploys the bot as a **single long-polling worker** with a **512 MB
machine** and a **1 GB volume** that keeps the SQLite database across deploys.
No domain, webhook, public port or TLS certificate is needed.

> The bot must run as **one process per `BOT_TOKEN`**. Two instances polling the
> same token make Telegram answer `409 Conflict` to both.

---

## 0. What you need

| Item | Where to get it |
| --- | --- |
| Fly.io account | https://fly.io/apps — a card may be required even for tiny apps |
| `BOT_TOKEN` | [@BotFather](https://t.me/BotFather) → `/newbot` |
| `ADMIN_ID` | your numeric id from [@userinfobot](https://t.me/userinfobot) |
| The repo | `https://github.com/zyadwaleedsec/cinema-radar` |

Cost: a 512 MB machine running 24/7 costs about **$4.25/month** in `fra`, plus
about **$0.15/month** for the volume — roughly **$4.40–4.60/month** in total.

Fly.io **waives the whole bill** when a *personal* organization's monthly total
is under **$5** (Pay As You Go with a card on file). This app is owned by a
personal org, so it is effectively **free**. Any extra resource that pushes the
monthly total to $5 or more makes the full amount payable — check before adding
machines, volumes or a second app.

Measured production usage: RSS ≈ **290 MB** (peak headroom below 512 MB), CPU
≈ **10%** of one shared core, database ≈ **27 MB**. 256 MB is *not* enough.
If a future change pushes memory near 512 MB, go back to `memory = "1gb"` — at
1 GB the monthly total is about $7.70, which is **not** waived.

---

## 1. Install `flyctl` (Windows PowerShell)

```powershell
iwr https://fly.io/install.ps1 -useb | iex
```

Close and reopen the terminal, then:

```powershell
fly version
fly auth login
```

`fly auth login` opens the browser; approve the CLI.

---

## 2. Clone the repo

```powershell
git clone https://github.com/zyadwaleedsec/cinema-radar.git
cd cinema-radar
```

You do **not** need Python or Docker on your machine: the image is built on
Fly's remote builder.

---

## 3. Create the app

App names are global on Fly, so the name is part of the project. This repo uses
`cinema-radar-eg`; if you rename it, put the same name in `fly.toml`
(`app = "..."`).

```powershell
fly apps create cinema-radar-eg
```

If you already created an app from the web UI, reuse it (and make sure
`fly.toml` matches its name). To start completely clean:

```powershell
fly apps destroy cinema-radar-eg   # only if you want a fresh start
```

---

## 4. Create the volume

The volume name **must** be `cinema_data_fra` (see `[[mounts]]` in `fly.toml`)
and it must be in the same region as the machine
(`primary_region = "fra"`).

```powershell
fly volumes create cinema_data_fra --region fra --size 1 --yes
```

> **Region matters for Premiere.** Premiere's Cloudflare edge answers `403` to
> the Paris (`cdg`) address range but serves Frankfurt (`fra`) normally. Keep
> the bot in `fra`; Paris cannot fetch Premiere showtimes.

Create exactly **one** volume: one volume = one machine.

### Keeping the region consistent

An app itself has no region: every **machine** and every **volume** does. Three
things must agree, or the deploy fails with `needs volumes ... <region>=1`:

| Thing | Value used here |
| --- | --- |
| `primary_region` in `fly.toml` | `fra` (Frankfurt) |
| the `cinema_data_fra` volume | `fra` |
| the single machine | `fra` |

Check them at any time:

```powershell
fly volumes list
fly machines list
```

Fix a mismatch (volume or machine in the wrong region):

```powershell
fly volumes list                  # note the id of the wrong-region volume
fly volumes destroy vol_xxxxxxxx  # delete it
fly machines list                 # destroy machines in the wrong region
fly scale count 0                 # or remove them one by one
fly volumes create cinema_data_fra --region fra --size 1 --yes
fly deploy --remote-only
fly scale count 1 --region fra
```

Do not use `cdg`: it is blocked by Premiere even though it is closer to Egypt.
`fra` (Frankfurt) is reachable by all three cinemas.

---

## 5. Set the secrets

`BOT_TOKEN` and `ADMIN_ID` are secrets, never committed.

```powershell
fly secrets set BOT_TOKEN="123456:ABC..." ADMIN_ID="8644303990"
```

Optional:

```powershell
fly secrets set DONATION_PHONE="01xxxxxxxxx"
fly secrets set CHANNEL_ID="-100xxxxxxxxxx"
```

`DB_PATH` is already set in `fly.toml` to `/data/cinemaradar.sqlite3`, together
with `HTTP_IMPERSONATE=chrome124` (VOX Egypt resets plain TLS clients).
Everything else (providers, cache TTLs) has a safe
default in `config.py` and can stay unset. The default
`PROVIDERS=vox,renaissance,premiere` includes Premiere: if you pin `PROVIDERS`
in a Fly secret or env var, add `premiere` to that list or the new cinema stays
hidden.

Check what is configured:

```powershell
fly secrets list
```

---

## 6. Deploy

```powershell
fly deploy --remote-only
```

`--remote-only` builds on Fly, so Docker Desktop is not required. The first
build takes a few minutes.

After the deploy:

```powershell
fly status
fly scale count 1 --region fra   # must be 1, never 2
fly logs
```

`fly logs` should show `Cinema Radar v4.9.0 starting` and no traceback.

---

## 7. Verify in Telegram

1. Open your bot and send `/start`.
2. Pick a language, then `/status` as the admin: it should answer.
3. Add one watch with `/add` and wait for the next poll cycle.

---

## 8. Update a running bot

```powershell
git pull
fly deploy --remote-only
```

The volume is not touched: users, watches and settings survive the deploy.

---

## 9. Useful commands

| Command | Why |
| --- | --- |
| `fly logs` | live logs (startup errors, polling conflicts) |
| `fly status` | machine state and image |
| `fly scale count 1` | force a single instance |
| `fly apps restart cinema-radar-eg` | restart without rebuilding |
| `fly ssh console` | shell inside the machine |
| `fly volumes list` | check the volume exists |
| `fly secrets list` | check configured secrets (values hidden) |
| `fly apps destroy cinema-radar-eg` | delete everything |

Back up the database:

```powershell
fly ssh console -C "cp /data/cinemaradar.sqlite3 /data/backup.sqlite3"
fly sftp get /data/backup.sqlite3 .\cinemaradar-backup.sqlite3
```

---

## 10. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `bash: gunicorn: command not found` | Fly used a buildpack, not the Dockerfile | `fly.toml` must contain `[build] dockerfile = "Dockerfile"` |
| `No dependencies found in pyproject.toml` | A `pyproject.toml` without `[project]` made the launcher pick buildpacks | keep only `ruff.toml` (this repo) or add real `[project]` dependencies |
| `Missing or invalid check type` | old `[checks]` block | this repo has no checks; the bot has no HTTP server |
| `needs volumes with name 'cinema_data_fra'` | volume not created, or in another region | `fly volumes create cinema_data_fra --region fra --size 1 --yes` |
| `409 Conflict: terminated by other getUpdates request` | two machines or two machines running the bot | `fly scale count 1`, and stop any local instance |
| `Process appears to have been OOM killed!` | 256 MB is not enough for Python + lxml + the cache | set `memory = "512mb"` in `[[vm]]` (the tested value), then `fly deploy` |
| VOX requests time out (`فوكس واقعة`, `ReadTimeout`) | `HTTP_IMPERSONATE` is unset, so plain httpx is used | keep `HTTP_IMPERSONATE = "chrome124"` in `[env]` of `fly.toml` |

### Check upstream access from the machine

```powershell
fly ssh console -a cinema-radar-eg -C "python -m scripts.probe"
```

It prints the proxy/impersonation env, DNS resolution, then calls VOX and
Renaissance with plain `httpx` and with `curl_cffi` Chrome impersonation:

- `200` with `httpx` → the network is fine.
- `200` only with `curl_cffi` → TLS fingerprinting; keep `HTTP_IMPERSONATE`.
- `403`/timeout in both, while it works from an Egyptian connection → the site
  blocks foreign/datacenter IPs. Use an Egyptian proxy
  (`fly secrets set HTTPS_PROXY=...`) or host the bot in Egypt.
| `database is locked` | bot running twice on the same SQLite file | keep one machine, never share one volume between machines |
| Machine restarts in a loop | bad token / missing secret | `fly logs`, then re-check `fly secrets list` |
| `instance refused connection ... :8080` | leftover `[http_service]` from the web launcher | remove it (already removed here) |

---

## 11. Alternative: run it on your own PC

If you only need it for yourself, a PC is free:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
# edit .env: BOT_TOKEN, ADMIN_ID
python -m main
```

See `docs/TECHNICAL.md` → *Deployment on a local laptop* for keeping it alive
with Task Scheduler.
