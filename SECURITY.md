# Security policy

## Supported versions

Only the latest release receives fixes.

## Reporting a vulnerability

Please **don't open a public issue**. Use GitHub's private reporting instead:
*Security → Report a vulnerability* on the repository page. Include what you found, how to
reproduce it, and which version you used. You'll get a reply within a week.

## What the app does that matters for security

- All data stays on your computer: `~/.local/share/focus-pomodoro/focus.db` and
  `~/.config/focus-pomodoro/widget.json`. The app makes no network requests, except the optional,
  user-triggered "Copy data from the old Docker version" (`http://localhost:8080`).
- It runs only these external programs: `notify-send`, `paplay` / `pw-play` / `aplay` and
  `gsettings` (the last only when you turn on system-wide shortcuts).
- Backups you import are treated as untrusted. Settings are validated and other fields are stored as
  data, never executed.
- The single-instance socket is per user and only accepts a fixed list of commands.
