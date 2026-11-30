# youtube_automate

Turns a topic into YouTube Shorts: find live-stream VODs for the topic,
let Claude pick the streams and the best moments, cut vertical 9:16 clips with English
captions, have Claude review each clip, then upload the approved ones. You run each step by hand.

```
make_clips.py  ──►  automate/queue.json  ──►  upload.py  ──►  YouTube
                     status "approved"                         status "uploaded" / "failed"
```

## Files

| File | What it does |
|---|---|
| `install.py` | One-command setup after cloning |
| `automate/make_clips.py` | Topic → streams → clips → Claude review → `queue.json` (rejects go to `rejected.json`) |
| `automate/sc_runner.py` | Runs the `stream-clips` skill with per-run language options (used by `make_clips.py`) |
| `automate/upload.py` | Uploads approved clips, best score first, via Upload-Post or your own Google API project |
| `automate/creators.json` | Spoken language per creator (`"hi"`, `"en"`, …). Claude fills in unknown ones; fix by hand |
| `automate/queue.example.json` | Example of one queue entry |
| `automate/tests/` | Unit tests (no network, no accounts) |

## Quick start

```bash
git clone https://github.com/bhzcode1/youtube_automate.git
cd youtube_automate
python install.py
```

`install.py` installs the Python packages, the video tools and the speech model, turns on the
commit guard, and lists what is left: signing in to the `claude` CLI and adding your upload
credentials (below). Safe to run again.

Then:

```bash
python automate/make_clips.py --topic "GTA 6" --streams 1 --clips 1   # makes clips, nothing uploaded
python automate/upload.py --dry-run                                   # shows what would go up
python automate/upload.py --max-uploads 1                             # uploads the best clip
```

Needs Python 3.11+, `ffmpeg` and the [`claude` CLI](https://docs.claude.com/en/docs/claude-code) on `PATH`.
The repo already contains the `stream-clips` skill; set `STREAMCLIPS_SKILL` only to use another copy.

## Your credentials

Everything personal is a file in `automate/` that `.gitignore` keeps out of git. Add only what you use:

| File | Needed for | What goes in it |
|---|---|---|
| `uploadpost_key.txt` | uploading via Upload-Post | your Upload-Post API key |
| `uploadpost_profile.txt` | uploading via Upload-Post | the Upload-Post profile linked to your channel |
| `client_secret.json` | uploading via your own Google project | OAuth client file from Google Cloud |
| `token.json` | (created for you) | your Google sign-in, made by `upload.py --auth-only` |
| `cookies.txt` | blocked / age-restricted YouTube videos | your YouTube cookies (see below) |

Making clips needs none of these, only the Claude CLI sign-in.

## One-time setup for uploading

Pick one way to upload. `upload.py` uses Upload-Post automatically when its key file exists.

**Upload-Post** (public posts; free plan: 10 posts a month)
1. Create an account at upload-post.com and connect your YouTube channel to a profile.
2. Save the API key in `automate/uploadpost_key.txt` and the profile name in `automate/uploadpost_profile.txt`.

**Your own Google API project** (videos stay private until Google audits the project; about 6 uploads a day)
1. In Google Cloud Console: create a project, enable **YouTube Data API v3**, set up the OAuth
   consent screen (External), then click **Publish app** so it is "In production". In
   "Testing" the sign-in expires after 7 days and uploads stop.
2. Create an OAuth client of type **Desktop app** and save it as `automate/client_secret.json`.
3. Sign in once by hand: `python automate/upload.py --auth-only`

These files hold secrets. Never commit them. See [SECURITY.md](SECURITY.md).

## Run

```bash
# make clips, then upload the best one
python automate/make_clips.py --topic "GTA 6" --keywords "gta 6,gta vi" --sources twitch
python automate/upload.py --max-uploads 1

# see what would be uploaded, upload nothing
python automate/upload.py --dry-run

# post one video of your own now (AI writes the title)
python automate/upload.py --add path/to/video.mp4
```

Logs: `automate/run.log`.

On the free Upload-Post plan use `--max-uploads 1`; when the monthly limit is reached the run
stops and the rest stay approved for later.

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

Started as a fork of [Youtube-clipper-skill](https://github.com/op7418/Youtube-clipper-skill) (MIT).
