"""yt-dlp wrappers. A stream is fetched as audio first; video only for the seconds that
become clips, so a 6-hour stream costs a few hundred MB instead of many GB."""

import shutil
import time
from pathlib import Path

from .common import Problem, read_json, run, say, write_json

META_KEYS = ("id", "title", "channel", "uploader", "duration", "view_count", "live_status",
             "is_live", "was_live", "webpage_url", "extractor_key", "timestamp",
             "release_timestamp", "upload_date")


def ytdlp_args(url, cookies=None):
    """Options every yt-dlp call for this URL needs."""
    args = ["--no-playlist", "--no-warnings"]
    youtube = "youtu" in url
    if youtube:
        # The default web/tv clients now hit "confirm you're not a bot" on this network.
        # android_music is the only client here that still returns the full 1080p60/1440p
        # ladder; the downloads fall back to plain android (360p) if it gets refused.
        args += ["--extractor-args", "youtube:player_client=android_music"]
    if youtube and not shutil.which("deno"):
        for runtime in ("node", "bun"):
            path = shutil.which(runtime)
            if path:
                args += ["--js-runtimes", f"{runtime}:{path}"]
                break
    if cookies:
        args += ["--cookies-from-browser", cookies]
    return args


def friendly(exc, url):
    """Turn common yt-dlp failures into the fix the user needs."""
    text = str(exc)
    low = text.lower()
    # before the age check: the bot message also says "Sign in to confirm"
    if "not a bot" in low:
        return Problem("YouTube is asking to confirm you're not a bot. Run again with "
                       "--cookies chrome, or wait a while.")
    if "confirm your age" in low or "sign in to confirm" in low or "age-restricted" in low:
        return Problem("YouTube needs a login for this video (age-restricted). Run again with "
                       "--cookies chrome (or the browser you are signed in with).")
    if "kick" in url and ("403" in text or "forbidden" in low):
        return Problem("Kick blocked the download. Run again with --cookies chrome.")
    if "subscriber" in low or "sub-only" in low or "only available to" in low:
        return Problem("This VOD is subscriber-only. Run again with --cookies <browser> from an "
                       "account that can watch it.")
    return exc if isinstance(exc, Problem) else Problem(text)


def metadata(url, args, work, refresh=False):
    cached = work / "meta.json"
    meta = read_json(cached)
    stale = meta and meta.get("live_status") == "is_live" and time.time() - meta.get("_at", 0) > 300
    if meta and not refresh and not stale:
        return meta
    import json
    try:
        full = json.loads(run(["yt-dlp", "-J", *args, "--", url], timeout=240))
    except Problem as exc:
        raise friendly(exc, url) from None
    meta = {k: full.get(k) for k in META_KEYS}
    meta["name"] = meta.get("channel") or meta.get("uploader") or "creator"
    meta["_at"] = time.time()
    write_json(cached, meta)
    return meta


def _finished(folder, stem):
    return [p for p in folder.glob(stem + ".*")
            if not p.name.endswith((".part", ".ytdl", ".json", ".tmp")) and ".part-" not in p.name]


def _with_client(args, client):
    """Swap the pinned youtube client for a fallback one, leaving the other options alone."""
    out, drop = [], False
    for item in args:
        if drop:
            drop = False
            continue
        if item == "--extractor-args":
            drop = True
            continue
        out.append(item)
    return [*out, "--extractor-args", f"youtube:player_client={client}"]


def audio(url, args, work, live=False):
    """The full audio track of the stream (reused between runs unless the stream is live)."""
    have = _finished(work, "audio")
    if have and not live:
        say(f"reusing downloaded audio ({have[0].stat().st_size / 1e6:.0f} MB)", "good")
        return have[0]
    for old in work.glob("audio.*"):
        old.unlink(missing_ok=True)
    say("downloading the audio track (video comes later, only for the clips)...", "step")
    extra = ["--live-from-start"] if live and "youtu" in url else []
    try:
        try:
            run(["yt-dlp", *args, *extra, "-f", "ba/b", "-N", "4",
                 "-o", str(work / "audio.%(ext)s"), "--", url], timeout=4 * 3600)
        except Problem:
            # android_music can be refused on some videos; 360p android audio still works.
            for old in work.glob("audio.*"):
                old.unlink(missing_ok=True)
            say("  audio refused by the first client, retrying with the fallback", "warn")
            run(["yt-dlp", *_with_client(args, "android"), *extra, "-f", "ba/b", "-N", "4",
                 "-o", str(work / "audio.%(ext)s"), "--", url], timeout=4 * 3600)
    except Problem as exc:
        raise friendly(exc, url) from None
    have = _finished(work, "audio")
    if not have:
        raise Problem("the download finished but no audio file appeared")
    say(f"audio ready ({have[0].stat().st_size / 1e6:.0f} MB)", "good")
    return have[0]


def video_slice(url, args, start, end, dest: Path, max_height):
    """Only [start, end] seconds of the video, as an mp4."""
    if dest.exists() and dest.stat().st_size > 50_000:
        return dest
    for old in dest.parent.glob(dest.stem + ".*"):
        old.unlink(missing_ok=True)
    fmt = (f"bv*[height<={max_height}][vcodec^=avc1]+ba/bv*[height<={max_height}]+ba/"
           f"b[height<={max_height}]/bv*+ba/b")
    # Client is pinned in ytdlp_args (android_music) because the web/tv clients are bot-checked
    # here; the format string already prefers h264 at the highest height.
    extra = []
    try:
        try:
            run(["yt-dlp", *args, *extra, "-f", fmt, "--merge-output-format", "mp4",
                 "--download-sections", f"*{max(0, start):.2f}-{end:.2f}",
                 "-o", str(dest.with_suffix(".%(ext)s")), "--", url], timeout=1800)
        except Problem:
            for old in dest.parent.glob(dest.stem + ".*"):
                old.unlink(missing_ok=True)
            say("  video refused by the first client, retrying with the fallback", "warn")
            run(["yt-dlp", *_with_client(args, "android"), *extra, "-f", fmt,
                 "--merge-output-format", "mp4",
                 "--download-sections", f"*{max(0, start):.2f}-{end:.2f}",
                 "-o", str(dest.with_suffix(".%(ext)s")), "--", url], timeout=1800)
    except Problem as exc:
        raise friendly(exc, url) from None
    got = _finished(dest.parent, dest.stem)
    if not got:
        raise Problem(f"no video came back for {start:.0f}-{end:.0f}s")
    if got[0] != dest:
        got[0].replace(dest)
    return dest
