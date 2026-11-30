"""Unit tests for automate/bot.py (no network, no Telegram).

    python -m unittest discover -s automate/tests -v
"""

import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bot  # noqa: E402
import upload as up  # noqa: E402


class Bot(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name, file in {"QUEUE": "queue.json", "LOG": "run.log", "UP_KEY": "key.txt"}.items():
            p = mock.patch.object(up, name, self.tmp / file)
            p.start()
            self.addCleanup(p.stop)
        up.UP_KEY.write_text("key", encoding="utf-8")
        p = mock.patch.object(bot, "send")
        self.sent = p.start()
        self.addCleanup(p.stop)

    def clip(self, who, score, status="approved", **kw):
        return {"file": f"C:/clips/{who}__stream/01_x.mp4", "score": score, "status": status,
                "yt_title": f"{who} clip", **kw}

    def test_when(self):
        now = datetime(2026, 12, 1, 14, 0)
        self.assertEqual(bot.when("18", now=now), "2026-12-01 18:00")
        self.assertEqual(bot.when("12", now=now), "2026-12-02 12:00")   # today's noon is gone
        self.assertEqual(bot.when("12", "today", now=now), "2026-12-01 12:00")
        self.assertEqual(bot.when("6", "2026-12-05", now=now), "2026-12-05 18:00")
        with self.assertRaises(ValueError):
            bot.when("15", now=now)

    def test_set_by_creator_runs_upload_for_that_file(self):
        up.save_queue([self.clip("mythpat", 70), self.clip("kaicenat", 90)])

        def book(cmd):
            q = up.load_queue()
            q[0].update(status="scheduled", scheduled_for=cmd[cmd.index("--at") + 1], job_id="J")
            up.save_queue(q)
            return 0

        with mock.patch.object(bot.subprocess, "call", side_effect=book) as call:
            reply = bot.handle("/set 18 MythPat tomorrow")
        cmd = call.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--match") + 1], "C:/clips/mythpat__stream/01_x.mp4")
        self.assertIn("booked", reply)
        self.assertIn("mythpat", reply)

    def test_set_unknown_creator_sends_nothing(self):
        up.save_queue([self.clip("mythpat", 70)])
        with mock.patch.object(bot.subprocess, "call") as call:
            self.assertIn("no approved clip", bot.handle("/set 12 nobody"))
        call.assert_not_called()

    def test_cancel_and_move_use_planned_numbers(self):
        up.save_queue([self.clip("a", 1, "scheduled", job_id="J1", scheduled_for="2099-01-01 18:00"),
                       self.clip("b", 1, "scheduled", job_id="J2", scheduled_for="2099-01-01 12:00")])
        with mock.patch.object(up, "cancel_scheduled", wraps=lambda e, k: e.update(status="approved")) as c:
            bot.handle("/cancel 1")   # 1 = earliest = b
        self.assertEqual(c.call_args.args[0]["job_id"], "J2")
        self.assertEqual([e["status"] for e in up.load_queue()], ["scheduled", "approved"])
        self.assertIn("already booked", bot.handle("/move 1 18 2099-01-01"))
        with mock.patch.object(up, "move_scheduled",
                               side_effect=lambda e, at, k: e.update(scheduled_for=at)):
            bot.handle("/move 1 12 2099-01-02")
        self.assertEqual(up.load_queue()[0]["scheduled_for"], "2099-01-02 12:00")

    def test_news_reports_posted_and_failed_once(self):
        up.save_queue([self.clip("a", 1, "scheduled", scheduled_for="2001-01-01 12:00"),
                       self.clip("b", 1, "scheduled", scheduled_for="2001-01-01 18:00")])
        seen = bot.snapshot()
        self.assertEqual(bot.news(seen), [])
        q = up.load_queue()
        q[0].update(status="uploaded", video_id="VID")
        q[1].update(status="failed", error="too long")
        up.save_queue(q)
        msgs = bot.news(seen)
        self.assertIn("https://youtube.com/shorts/VID", msgs[0])
        self.assertIn("too long", msgs[1])
        self.assertEqual(bot.news(bot.snapshot()), [])


if __name__ == "__main__":
    unittest.main()
