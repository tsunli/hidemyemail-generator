# Repository Guidelines

## Project Structure & Module Organization
This repository is a small Python CLI for generating and syncing iCloud Hide My Email aliases. Core logic lives in [`main.py`](/Users/lzq/workspace/chatgpt/claw/autoregisgter/hidemyemail-generator/main.py) and the [`icloud/`](/Users/lzq/workspace/chatgpt/claw/autoregisgter/hidemyemail-generator/icloud) package. `cli.py` provides a Click-based wrapper, while `run.sh` is a simple local helper. Documentation assets live in [`docs/`](/Users/lzq/workspace/chatgpt/claw/autoregisgter/hidemyemail-generator/docs). Local runtime files such as `headers.txt`, `accounts.txt`, and `emails.txt` are environment-specific and should stay untracked.

## Build, Test, and Development Commands
Use `uv` for dependency and runtime management.

- `uv sync`: install project dependencies into the local virtual environment.
- `uv run main.py login`: log in with Playwright and refresh `headers.txt`.
- `uv run main.py sync`: pull existing aliases from Apple into `emails.txt`.
- `uv run main.py generate --count 5 --label "team batch"`: generate new aliases.
- `uv run cli.py generate --count 5`: run the Click wrapper instead of the argparse entrypoint.

## Coding Style & Naming Conventions
Target Python 3.14+ as declared in `pyproject.toml`. Follow PEP 8 with 4-space indentation, `snake_case` for functions and modules, and `UPPER_SNAKE_CASE` for constants such as `KEEPALIVE_INTERVAL`. Prefer small helper functions, explicit async boundaries, and direct logging through `rich` instead of ad hoc `print()` calls. No formatter or linter is configured yet, so keep diffs tidy and consistent with surrounding code.

## Testing Guidelines
There is no committed test suite today. For non-trivial changes, add focused `pytest` tests under a new `tests/` directory and name files `test_<feature>.py`. At minimum, run a smoke check before opening a PR, for example `uv run main.py sync` or a targeted login/generate flow against non-production credentials.

## Commit & Pull Request Guidelines
Recent history uses short conventional subjects such as `feat(cli): ...`, `chore: ...`, `docs: ...`, mixed with occasional refactor commits. Prefer the conventional style and keep the subject imperative and under 72 characters. PRs should explain the behavior change, list manual verification steps, and include screenshots when docs or browser-assisted login flows change.

## Security & Configuration Tips
Never commit Apple cookies, account credentials, generated addresses, or debug captures. Review changes to `headers.txt`, `accounts.txt`, Playwright login code, and request headers carefully, because stale or leaked session data will break automation or expose user accounts.
