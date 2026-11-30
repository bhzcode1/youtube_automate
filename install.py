#!/usr/bin/env python3
"""One-command setup after cloning. Safe to run again.

    python install.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
AUTO = ROOT / "automate"


def step(title, cmd):
    print(f"\n== {title}", flush=True)
    if subprocess.call(cmd, cwd=ROOT) != 0:
        sys.exit(f"\nFailed: {title}. Fix the error above, then run python install.py again.")


def main():
    if sys.version_info < (3, 11):
        sys.exit(f"Python 3.11+ needed, this is {sys.version.split()[0]}.")
    step("Python packages for uploading", [sys.executable, "-m", "pip", "install", "-r",
                                           str(AUTO / "requirements.txt")])
    step("Video tools and speech model", [sys.executable,
                                          str(ROOT / "stream-clips" / "scripts" / "setup_env.py")])
    if (ROOT / ".git").exists() and shutil.which("git"):
        subprocess.call(["git", "config", "core.hooksPath", ".githooks"], cwd=ROOT)
        print("\n== Commit guard on: git will refuse to commit your credential files")

    print("\n== What's left")
    todo = []
    if not shutil.which("claude"):
        todo.append("Install the Claude CLI (https://docs.claude.com/en/docs/claude-code), "
                    "run `claude` once and sign in.")
    if not ((AUTO / "uploadpost_key.txt").exists() or (AUTO / "client_secret.json").exists()):
        todo.append("To upload: add automate/uploadpost_key.txt + uploadpost_profile.txt, or "
                    "automate/client_secret.json (README: 'One-time setup for uploading').")
    for i, t in enumerate(todo, 1):
        print(f"  {i}. {t}")
    if not todo:
        print("  nothing: Claude CLI found and upload credentials present")
    print("\nREADY. Try:\n  python automate/make_clips.py --topic \"GTA 6\" --streams 1 --clips 1\n"
          "  python automate/upload.py --dry-run")


if __name__ == "__main__":
    main()
