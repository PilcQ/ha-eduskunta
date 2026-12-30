# AGENTS.md

## Common rules (same in every PilcQ repo)

- Do not read the whole repository. Start with the files under "What to read first" and read more only when the task needs it.
- Search large files before reading them, and read only the relevant part.
- For bugs, find the cause first: read the failing code and every caller. For security reviews, read all related code.
- Make the smallest change that solves the task. No unrelated refactoring or new dependencies without asking.
- Run the tests before saying a change works. Say what you could not run.
- The repo is public: never commit secrets, private keys, tokens or personal data.
- Work on a branch and open a pull request. Do not push to `main`, tag or release without permission.
- Update `README.md` when behaviour, setup or files change.

## What to read first

Eduskunta: Home Assistant integration for Finnish Parliament open data (votes, sessions, members), with a bundled card.

1. `README.md` (only the sections the task needs)
2. `custom_components/eduskunta/manifest.json`
3. `custom_components/eduskunta/__init__.py`
4. `custom_components/eduskunta/coordinator.py` (data flow)

## Where things are

- Paths below are in `custom_components/eduskunta/` unless they start with a folder name.
- API client: `api.py`, data model: `model.py`
- Topics: `rollcall.py`, `sessions.py`, `funding.py`, `lobbying.py`, `interests.py`, `broadcast.py`, `chamber.py`, `work.py`
- `frontend/eduskunta-card.js` is a copy of the latest PilcQ/eduskunta-card release. Change it there, then run `scripts/update_card.sh`.
- Extra docs: `docs/`
- Translations: `translations/` (change every language together); tests: `tests/`

## Test

```bash
pip install -r requirements_test.txt
ruff check . && ruff format --check .
pytest -q
```

## Do not break

- CI compares the bundled card with the latest card release.
- Pushing a `v*` tag publishes a release (`.github/workflows/release.yml`), so never tag without permission.
- Distribution is the Home Assistant Marketplace, not HACS. Once accepted to the Marketplace, the major version is at least 1.
- Releases are GitHub Releases with a downloadable file attached.
- `README.md` keeps its badges and, at the bottom, the support info with the Buy Me a Coffee (pilcq) link and badge.
