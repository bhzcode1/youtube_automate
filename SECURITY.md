# Security

## Reporting a problem

Please do not open a public issue for a security problem. Use GitHub's
**Security → Report a vulnerability** on this repository.

## Your credentials

All credentials live as files in `automate/` (see the README table) and are listed in
`.gitignore`. To also block them, and token-like strings, at commit time, run once per clone:

```bash
git config core.hooksPath .githooks
```

If a credential ever reaches git, **revoke it first** (Upload-Post dashboard, Google Cloud
Console → Credentials, Telegram @BotFather `/revoke`). Deleting the commit is not
enough: forks and caches keep it.

`automate/cookies.txt` is your full YouTube login. Treat it like a password.

## What the code does to stay safe

- Links are passed to `yt-dlp` after `--`, so a link can never be read as an option (`--exec`).
- No `shell=True`, no `eval`. Every subprocess gets an argument list.
- Claude only gets the `Read` tool, and only while reviewing a clip.
- HTTP calls go over HTTPS, with timeouts.

## Recommended GitHub settings (owner)

Settings → Code security: turn on **Private vulnerability reporting**, **Secret scanning** with **Push protection**, and
**Dependabot alerts** (`.github/dependabot.yml` already asks for weekly update PRs).
Settings → Branches: protect `main` (no force pushes, no deletion). Turn on 2FA on your account.
