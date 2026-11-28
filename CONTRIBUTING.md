# Contributing to Focus Pomodoro

Thanks for helping! Bug reports, ideas, docs and code are all welcome. Please follow the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Ways to help

- **Report a bug** or **suggest a feature** with the issue templates.
- **Pick something from [docs/ROADMAP.md](docs/ROADMAP.md)**. Items marked ⭐ are good first issues.
  Comment on (or open) an issue first so nobody else works on the same thing.
- **Improve the docs**, or try the app on your distribution or desktop and tell us what breaks.

## Set up

You need Linux, Python 3.10+ and `git`.

```bash
git clone https://github.com/sachinpathak1024/Focus_Pomodoro.git
cd Focus_Pomodoro
make venv            # creates .venv with the app (editable) + pytest + ruff
make run-sandbox     # runs from source with throwaway data in ./.sandbox
```

`make run-sandbox` uses its own data folder and its own single-instance key, so it runs next to an
installed copy without touching your real tasks. `make run` uses your real data.

Without `make`: `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`, then
`FOCUS_POMODORO_HOME=$PWD/.sandbox .venv/bin/python -m focus_pomodoro --dashboard`.

## Before you open a pull request

```bash
make lint            # ruff
make test            # pytest, headless (QT_QPA_PLATFORM=offscreen)
```

To try your change as a real installed app: `make deb && make install`. Don't run
`sudo apt install ./dist/...deb` directly: apt can't read files inside your home folder as its `_apt`
user and prints an "unsandboxed as root" notice. `make install` installs from a temporary copy instead.

- Keep pull requests small and focused; one feature or fix per PR.
- Add or update tests. Timer and data rules belong in `core/` with plain unit tests; UI changes get
  at least a smoke test in `tests/test_ui.py`.
- Add screenshots for visible changes.
- Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).

## Where things go

Read [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) first. In short:

| You're changing… | Edit | Remember |
|---|---|---|
| How the timer behaves, what's stored | `core/` | No Qt imports; take the clock as a parameter |
| Saving / loading | `db/database.py` | Schema change = **append** a migration + a test |
| A window or section | `ui/` | Only change state through `engine.post(...)` |
| Colours, spacing | `ui/style.py` | Use the `C` tokens, not new hex values |
| A keyboard shortcut | `ui/shortcuts.py` + the handler | Then `make shortcuts-doc` (CI checks it) |
| Sounds, notifications, desktop integration | `system/` | Must fail quietly when a tool is missing |

## Code style

- `ruff` decides formatting questions; line length 130.
- Plain, descriptive names; a docstring on every module and on anything non-obvious.
- User-facing text: short, friendly, sentence case, no jargon.

## Commits and releases

- Write commit messages in the imperative ("Add recurring tasks"), with details in the body if needed.
- Maintainers release by bumping `__version__` in `src/focus_pomodoro/__init__.py`, moving
  **Unreleased** notes under the new version in the changelog, and pushing a tag `vX.Y.Z`. The
  release workflow builds the `.deb` and attaches it to the GitHub release.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
