# youtube_automate

Turns a topic into YouTube Shorts with no human step: find live-stream VODs for the topic,
let Claude pick the streams and the best moments, cut vertical 9:16 clips with English
captions, have Claude review each clip, then upload the approved ones on a daily schedule.

```
make_clips.py  ──►  automate/queue.json  ──►  upload.py  ──►  YouTube
 (Person A)          status "approved"         (Person B)      status "uploaded" / "failed"
```

`run_daily.py` runs both steps and installs the daily Windows scheduled task.

## Files

| File | What it does |
|---|---|
| `automate/make_clips.py` | Topic → streams → clips → Claude review → `queue.json` (rejects go to `rejected.json`) |
| `automate/sc_runner.py` | Runs the `stream-clips` skill with per-run language options (used by `make_clips.py`) |
| `automate/upload.py` | Uploads approved clips, best score first, via Upload-Post or your own Google API project |
| `automate/run_daily.py` | Runs both steps; `--install HH:MM` creates the daily scheduled task; `--slots` books fixed post times |
| `automate/bot.py` | Telegram bot: pick, move, cancel booked posts from your phone; notifies results |
| `automate/creators.json` | Spoken language per creator (`"hi"`, `"en"`, …). Claude fills in unknown ones; fix by hand |
| `automate/queue.example.json` | Example of one queue entry |
| `automate/tests/` | Unit tests (no network, no accounts) |

## Needs

- Python 3.11+, `ffmpeg`, and the `claude` CLI on `PATH`
- The `stream-clips` Claude skill installed in `~/.claude/skills/stream-clips` (or `STREAMCLIPS_SKILL` set to its folder)
- `pip install -r automate/requirements.txt`

## One-time setup for uploading

Pick one way to upload. `upload.py` uses Upload-Post automatically when its key file exists.

**Upload-Post** (public posts; free plan: 10 posts a month)
1. Create an account at upload-post.com and connect your YouTube channel to a profile.
2. Save the API key in `automate/uploadpost_key.txt` and the profile name in `automate/uploadpost_profile.txt`.

**Your own Google API project** (videos stay private until Google audits the project; about 6 uploads a day)
1. In Google Cloud Console: create a project, enable **YouTube Data API v3**, set up the OAuth
   consent screen (External), then click **Publish app** so it is "In production". In
   "Testing" the sign-in expires after 7 days and the daily run stops.
2. Create an OAuth client of type **Desktop app** and save it as `automate/client_secret.json`.
3. Sign in once by hand: `python automate/upload.py --auth-only`

These files hold secrets and are in `.gitignore`. Never commit them.

## Run

```bash
# one full run by hand
python automate/run_daily.py --topic "GTA 6" --keywords "gta 6,gta vi" --sources twitch --max-uploads 1

# see what would be uploaded, upload nothing
python automate/upload.py --dry-run

# post one video of your own now (AI writes the title)
python automate/upload.py --add path/to/video.mp4

# daily at 12:00 (Windows Task Scheduler): post 1 clip, Telegram the result, then make
# clips for tomorrow. Topics separated by ";" take turns, one per day.
python automate/run_daily.py --topic "GTA 6;Samay Raina;podcast;gaming" --max-uploads 1 --install 12:00
```

The daily run posts a clip made by the *previous* run, so the post goes out right at the
task's time. On the very first day, make clips by hand first (`python automate/make_clips.py --topic "GTA 6"`).
With `automate/telegram.json` (see below) you get "Uploaded a video" with the link, a failure
reason, or "No video posted today".

Logs: `automate/run.log`. A scheduled run's console output: `automate/task_output.log`.

On the free Upload-Post plan use `--max-uploads 1` with the daily task; when the monthly limit
is reached the run stops and the rest stay approved for later.

## Cloud: no PC, phone only (GitHub Actions)

`.github/workflows/daily.yml` runs every day at 12:00 IST on GitHub's servers (free for a
public repo): it posts one approved clip, sends a Telegram message ("Uploaded a video" +
link, the failure reason, or "No video posted today"), then makes clips for tomorrow.
Topics take turns, one per day. The queue and clips are kept in the Actions cache between
runs. The clip tool is vendored in `stream-clips/`; its config is `automate/cloud/`.

**One-time setup:** repo → Settings → Secrets and variables → Actions → New repository secret:

| Secret | Value |
|---|---|
| `UPLOADPOST_KEY` | Upload-Post API key |
| `UPLOADPOST_PROFILE` | Upload-Post profile name |
| `TELEGRAM_TOKEN` | bot token from @BotFather |
| `TELEGRAM_CHAT_ID` | your chat id (a number) |
| `CLAUDE_CODE_OAUTH_TOKEN` | output of `claude setup-token` (uses your Claude plan) |
| `YT_COOKIES` | optional: contents of a YouTube `cookies.txt` |

**From the phone (GitHub app):** Actions → Daily post → **Run workflow** to run now (optionally
with other topics), or ⋯ → **Disable workflow** to pause. The very first run has no clips yet,
so it posts nothing; run it a second time to post.

**Limits:** YouTube often blocks downloads from cloud servers, so YouTube-only topics may make
no clips (Twitch works; `YT_COOKIES` sometimes helps). GitHub may start the run a few minutes
late, and pauses scheduled runs after 60 days without a commit (re-enable in the app). Run
logs of a public repo are public; secrets are hidden. Free Upload-Post plan: ~10 posts a month.

## Two posts a day, even with the PC off

Upload-Post can hold a video and post it at a set time, so the PC only has to be on once a
day (any time before the slots) to make clips and send them:

```bash
# daily at 08:00: make clips, then book today's remaining and tomorrow's 12:00 and 18:00 slots
python automate/run_daily.py --topic "GTA 6" --keywords "gta 6,gta vi" --sources twitch --slots 12:00,18:00 --install 08:00

# book one slot by hand (local time; best approved clip, or --match part-of-path)
python automate/upload.py --at "2026-12-01 12:00"
```

Times are this PC's clock. A booked slot is never booked twice. Each booking uses one
Upload-Post credit right away (two a day is ~60 a month; the free plan has 10). Cancelling
gives it back. `upload.py --check` records which booked posts went out; the bot runs it.

**Phone control (Telegram)**
1. Message `@BotFather`, send `/newbot`, copy the token.
2. Message your new bot once, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, copy `chat.id`.
3. Save `automate/telegram.json`: `{"token": "<TOKEN>", "chat_id": 123456789}` (in `.gitignore`).
4. Run `python automate/bot.py`, or start it at logon:
   `schtasks /Create /SC ONLOGON /TN youtube_bot /TR "pythonw E:\path\to\automate\bot.py" /F`

Commands: `/clips [creator]`, `/set 12|18 <n|creator> [tomorrow|2026-12-01]`, `/planned`,
`/move <n> 12|18 [day]`, `/cancel <n>`, `/status`. Only your `chat_id` is answered. The bot
tells you when posts are booked, posted or failed. It runs on the PC, so while the PC is off
use the Upload-Post dashboard to cancel or move posts; the bot reports what happened when
the PC is back on.

## Finding specific creators (e.g. Indian streamers)

The search only finds the most-viewed "<topic> stream" videos. To include particular creators,
list them in `~/StreamClips/watchlist.txt`; each one's newest matching video from the last 48
hours becomes a candidate:

```
youtube:@MYTHPAT | gta 6
twitch:kaicenat | gta 6
```

Put their spoken language in `automate/creators.json` (`"Mythpat": "hi"`) so the captions
are translated to English without a guess.

## When YouTube blocks a download

"Needs a login", "not a bot" or "age-restricted": export your YouTube cookies (Netscape
format, e.g. with the "Get cookies.txt LOCALLY" extension) to `automate/cookies.txt`.
`make_clips.py` uses it automatically. `--cookies chrome` usually fails on Windows, because
Chrome locks and encrypts its cookies. Such a stream is not marked as done, so the next
run retries it and reuses the saved transcript. The cookies file is your login: it is in
`.gitignore`, never share it.

Long streams take about 15 minutes per stream hour to transcribe; `--section 0:00:00-1:00:00`
on `make_clips.py` limits a run to one part.

## Tests

```bash
python -m unittest discover -s automate/tests -v
```

## Rights

Uploading other people's streams can bring copyright strikes. Prefer creators who allow
clipping; every description credits the original stream.

See `AUTOMATION_PLAN.md` for the original design and the split between Person A and Person B.
Started as a fork of [Youtube-clipper-skill](https://github.com/op7418/Youtube-clipper-skill) (MIT).
