"""Telegram bot: pick, move and cancel the daily Upload-Post slots from your phone.

    python automate/bot.py      # keep running (Task Scheduler "at logon"); needs automate/telegram.json:
                                # {"token": "<from @BotFather>", "chat_id": <your chat id>}

Upload-Post holds scheduled videos and posts them itself, so posts go out with this PC off.
The bot only works while the PC is on; when it is off, use the Upload-Post dashboard.

Commands (only your chat_id is answered):
    /clips [creator]              approved clips, best first, numbered
    /set 12 <n|creator> [day]     book noon: clip n from /clips, or that creator's best clip
    /set 18 <n|creator> [day]     book 18:00. day: today (default), tomorrow or 2026-12-01
    /planned                      booked posts, numbered
    /move <n> 12|18 [day]         change the time of booked post n
    /cancel <n>                   cancel booked post n (the clip goes back to /clips)
    /status                       last 5 posted / failed
"""

import json
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

import upload as up

HERE = Path(__file__).resolve().parent
CONF_FILE = HERE / "telegram.json"
SLOTS = {"12": "12:00", "12:00": "12:00", "18": "18:00", "18:00": "18:00", "6": "18:00"}
CHECK_EVERY = 600   # seconds between Upload-Post result checks
CONF = {}


def load_conf():
    CONF.update(json.loads(CONF_FILE.read_text(encoding="utf-8")))


def send(text):
    try:
        requests.post(f"https://api.telegram.org/bot{CONF['token']}/sendMessage",
                      data={"chat_id": CONF["chat_id"], "text": text[:4000]}, timeout=30)
    except requests.RequestException:
        pass   # a lost notice must never stop the bot


def creator(e):   # clip folder is <creator>__<stream>
    return Path(e.get("file", "")).parent.name.split("__")[0]


def label(e):
    return f"[{creator(e)}] {up.clean_title(e.get('yt_title'))} ({e.get('score')})"


def approved(queue):
    return sorted((e for e in queue if e.get("status") == "approved"),
                  key=lambda e: e.get("score") or 0, reverse=True)


def planned(queue):
    return sorted((e for e in queue if e.get("status") == "scheduled"),
                  key=lambda e: e.get("scheduled_for", ""))


def when(slot_word, day_word=None, now=None):
    """'12', 'tomorrow' -> '2026-12-01 12:00'. No day: today, or tomorrow once today's is gone."""
    if slot_word not in SLOTS:
        raise ValueError("slot must be 12 or 18")
    now, slot = now or datetime.now(), SLOTS[slot_word]
    if day_word in (None, "today"):
        day = now.date()
        if day_word is None and f"{day} {slot}" <= f"{now + timedelta(minutes=10):%Y-%m-%d %H:%M}":
            day += timedelta(days=1)
    elif day_word == "tomorrow":
        day = now.date() + timedelta(days=1)
    else:
        day = date.fromisoformat(day_word)
    return f"{day} {slot}"


def pick(queue, n, lookup):
    """Item n (1-based) of lookup(queue), or None."""
    items = lookup(queue)
    return items[int(n) - 1] if n.isdigit() and 1 <= int(n) <= len(items) else None


def handle(text):
    cmd, *args = text.split()
    cmd = cmd.split("@")[0].lower()
    queue, key = up.load_queue(), up.read_text(up.UP_KEY)
    if cmd == "/clips":
        want = " ".join(args).lower()
        rows = [f"{i}. {label(e)}" for i, e in enumerate(approved(queue), 1) if want in creator(e).lower()]
        return "\n".join(rows[:30]) or "no approved clips"
    if cmd == "/planned":
        rows = [f"{i}. {e['scheduled_for']} {label(e)}" for i, e in enumerate(planned(queue), 1)]
        return "\n".join(rows) or "nothing booked"
    if cmd == "/status":
        done = [e for e in queue if e.get("status") in ("uploaded", "failed")]
        done.sort(key=lambda e: e.get("uploaded_at") or e.get("added") or "")
        return "\n".join(f"{e['status']}: {label(e)} {e.get('error', '')[:100]}"
                         for e in done[-5:]) or "nothing posted yet"
    if cmd == "/set" and len(args) >= 2:
        day_word = args[2] if len(args) > 2 else None
        at = when(args[0], day_word)
        clip = pick(queue, args[1], approved)
        if clip is None:
            clip = next((e for e in approved(queue) if args[1].lower() in creator(e).lower()), None)
        if clip is None:
            return f"no approved clip '{args[1]}'; see /clips"
        # shortcut: the bot waits while the file uploads (minutes); fine for one user
        send(f"sending {label(clip)} for {at}...")
        subprocess.call([sys.executable, str(HERE / "upload.py"), "--at", at, "--match", clip["file"]])
        booked = next((e for e in planned(up.load_queue()) if e.get("file") == clip["file"]), None)
        return (f"booked {at}: {label(booked)}" if booked
                else f"not booked (slot taken? see /planned, or automate/run.log)")
    if cmd == "/move" and len(args) >= 2:
        post = pick(queue, args[0], planned)
        if post is None:
            return f"no booked post {args[0]}; see /planned"
        at = when(args[1], args[2] if len(args) > 2 else None)
        if any(e.get("scheduled_for") == at for e in planned(queue)):
            return f"{at} is already booked; /cancel that one first"
        up.move_scheduled(post, at, key)
        up.save_queue(queue)
        return f"moved to {at}: {label(post)}"
    if cmd == "/cancel" and args:
        post = pick(queue, args[0], planned)
        if post is None:
            return f"no booked post {args[0]}; see /planned"
        at = post["scheduled_for"]
        up.cancel_scheduled(post, key)
        up.save_queue(queue)
        return f"cancelled {at}: {label(post)}"
    return __doc__.split("Commands")[1]


def snapshot():
    return {e.get("file"): (e.get("status"), e.get("scheduled_for")) for e in up.load_queue()}


def news(before):
    """Messages for scheduled / posted / failed changes since `before`."""
    out = []
    for e in up.load_queue():
        if (e.get("status"), e.get("scheduled_for")) == before.get(e.get("file")):
            continue
        if e.get("status") == "scheduled":
            out.append(f"booked {e['scheduled_for']}: {label(e)}")
        elif e.get("status") == "uploaded":
            vid = str(e.get("video_id") or "")
            link = (vid if vid.startswith("http") else f"https://youtube.com/shorts/{vid}" if vid
                    else "YouTube is still processing it; see YouTube Studio")
            out.append(f"Uploaded a video: {label(e)}\n{link}")
        elif e.get("status") == "failed":
            out.append(f"FAILED: {label(e)}\n{e.get('error', '')[:300]}")
    return out


def check():
    subprocess.call([sys.executable, str(HERE / "upload.py"), "--check"])


def main():
    load_conf()
    seen = snapshot()
    check()   # posts that went out while the PC was off
    for msg in news(seen):
        send(msg)
    send("bot on. booked:\n" + handle("/planned"))
    seen, offset, last_check = snapshot(), 0, time.monotonic()
    while True:
        try:
            r = requests.get(f"https://api.telegram.org/bot{CONF['token']}/getUpdates",
                             params={"offset": offset, "timeout": 50}, timeout=60).json()
        except (requests.RequestException, ValueError):
            time.sleep(10)   # offline: try again
            continue
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            m = u.get("message") or {}
            if m.get("chat", {}).get("id") != CONF["chat_id"] or not m.get("text", "").startswith("/"):
                continue   # only you control the bot
            try:
                send(handle(m["text"]))
            except Exception as e:   # a bad command must not kill the bot
                send(f"error: {e}")
            seen = snapshot()   # the reply already said what changed
        if time.monotonic() - last_check > CHECK_EVERY:
            check()
            last_check = time.monotonic()
        for msg in news(seen):   # also catches what run_daily booked
            send(msg)
        seen = snapshot()


if __name__ == "__main__":
    main()
