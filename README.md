# url-bin - small-disk edition (Render)

Telegram bot: send links / magnets / .torrent files, get the files back (up to 2 GB).

**What is different in this edition**
- Runs in Docker on Render (free plan works).
- Checks free **RAM and disk** before every job; extra jobs wait in a queue.
- Big **videos** are read straight from the link and uploaded as **streamable MP4 parts
  with a thumbnail**, so a 2 GB file never has to fit on a small disk.
- Cancel button, seeds/leechers, and many links at once (as in the VPS version).

> **Vercel will not work.** Vercel only runs short serverless functions (10-60 s, no background
> process, no aria2/ffmpeg). A Telegram downloader needs a long-running process. Use Render (below),
> Railway, Fly.io, Koyeb or any VPS instead.

---

## Installation guide (about 10 minutes)

### 1. Get your Telegram keys
1. Open **@BotFather** -> `/newbot` -> copy the **BOT_TOKEN**.
2. Go to https://my.telegram.org -> *API development tools* -> copy **API_ID** and **API_HASH**.
3. (Optional) Get your own Telegram user ID from **@userinfobot** to put in `ALLOWED_USERS`.

### 2. Put the code on GitHub
1. Create a new **private** repository on GitHub.
2. Unzip this project and upload **everything inside the folder** (`Dockerfile`, `render.yaml`,
   `requirements.txt`, `bot_core/` ...). The `Dockerfile` must be at the top level of the repo.
3. Commit.

### 3. Deploy on Render
1. Sign in at https://render.com with GitHub.
2. Click **New +** -> **Blueprint** -> pick your repo -> **Apply**
   (it reads `render.yaml`). Or: **New +** -> **Web Service** -> your repo -> *Runtime: Docker* -> *Instance type: Free*.
3. Fill in the environment variables:

| Variable | Value |
|---|---|
| `BOT_TOKEN` | from BotFather |
| `API_ID` | from my.telegram.org |
| `API_HASH` | from my.telegram.org |
| `ALLOWED_USERS` | your Telegram ID(s), comma-separated (recommended) |

   The tuning variables are already filled by `render.yaml`. You can change them later
   in *Environment* (see the table below).
4. Wait for the build to finish. The log should show the bot starting. Open the bot in Telegram, send `/start`.

### 4. Keep the free instance awake
Render's free web service sleeps after ~15 minutes without web traffic. The bot pings its own URL
every 9 minutes (automatic on Render). For extra safety, add a free monitor at https://uptimerobot.com
that opens `https://YOUR-SERVICE.onrender.com/health` every 5 minutes.

### 5. Test
- Send 3-4 links in one message -> each gets a status message with a **Cancel** button;
  extra ones say they are waiting for a slot / RAM / disk.
- Send a magnet -> status shows **Seeds / Leechers**.
- Send a big video link (> 300 MB) -> it is uploaded as `name_part000.mp4`, `name_part001.mp4`, ...

---

## Settings (Environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `MAX_FILE_BYTES` | 2147483648 | Largest total file (2 GB) |
| `MAX_CONCURRENT` | 2 | Jobs running at once |
| `RAM_PER_JOB_MB` | 120 | Free RAM needed to start another job |
| `DISK_PER_JOB_MB` | 400 | Disk assumed per job when scheduling |
| `DISK_RESERVE_MB` | 100 | Disk always left free |
| `DISK_BUDGET_MB` | 0 | Hard cap for download space (0 = use real free disk). Set e.g. `200` for a 200 MB disk |
| `SPLIT_ABOVE_MB` | 300 | Videos bigger than this are streamed in parts |
| `PART_MB` | 80 | Size of each part (use 40-50 on a tiny disk) |
| `MAX_LINKS_PER_MESSAGE` | 20 | Links processed per message |

Render's free plan has 512 MB RAM; the bot reads the container's real RAM and disk limits.

## How big files behave on a small disk
| Source | Behaviour |
|---|---|
| Direct / Bunkr **video** > `SPLIT_ABOVE_MB` | Streamed in parts, each part uploaded then deleted (needs ~2 parts of free disk) |
| Direct / Bunkr video that fits | Normal download, then upload |
| Direct file that is **not a video** and bigger than free disk | Refused with a clear message |
| Torrent / magnet | Needs the full size on disk. If it is bigger than free disk it stops with a message |
| Social (YouTube etc.) | Downloaded only if it fits the free disk |

Notes
- Parts are cut at keyframes, so each part is a separate playable video (not one continuous file).
  Source files whose codecs MP4 can't hold (some WebM/MKV) may fail to split.
- Torrents from cloud hosts are slow (no incoming connections) and some hosts restrict them. Check your host's rules.
- Queue is first-come-first-served.
- Render free disk and RAM are small and wiped on every restart; nothing important is stored.

## Update later
Edit files on GitHub -> Render redeploys automatically (`autoDeploy: true`).

## Troubleshooting
- **Build fails**: make sure `Dockerfile` is at the repo root.
- **Bot silent**: check Render *Logs*; confirm `BOT_TOKEN`, `API_ID`, `API_HASH`.
- **"Not enough free disk space"**: lower `DISK_RESERVE_MB` or wait for running jobs.
- **Bot goes to sleep**: set up the UptimeRobot monitor in step 4.
