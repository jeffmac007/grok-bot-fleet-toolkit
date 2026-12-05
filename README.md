# grok-bot-fleet-toolkit

The generic tooling and templates behind a fleet of about 16 single-job [Grok Bots](https://grok.com/builders),
run by Jeffrey MacPherson ([@JeffMacTV](https://x.com/JeffMacTV)) for SoundBlasters and other automation.

The idea: many small bots that each do one job, one coordinator bot, and a few plain scripts
that keep every bot honest about what is true and what is actually done.

| Piece | What it does | Where |
| --- | --- | --- |
| STATE.md per bot + wake/stamp check | A file, not chat memory, is the source of truth. The check validates sections, freshness, listed paths and secret-looking values. | `tools/state_check.py`, `templates/STATE.md` |
| Deliverable gate | Renders a file to PNGs, rejects blank output, builds a flattened PDF, prints proof lines before a bot may say "done". | `tools/verify_deliverable.py` |
| US-exit-IP gate | Five geolocation sources must agree on US before any sign-in. | `tools/us_exit_check.py` |
| CLEAR / FLAG rules | Do harmless work without asking, stop for approval on anything with side effects. | `templates/working-rules.md` |
| Fleet hard rules | A short rule list that overrides stale memory. | `templates/fleet-hard-rules.md` |
| Approval cards | Rule, profile and routine changes apply only after the owner's tap in the owning bot's chat. | `templates/approval-card-flow.md` |
| Event-triggered routines | Wake on an event, check the caller, run the state check, report once. | `templates/event-triggered-routine.md` |
| Hardened SFTP drop | Chrooted, SFTP-only supplier upload server with firewall, fail2ban and auto-updates. | `sftp-drop/` |

Read [docs/architecture.md](docs/architecture.md) for how the pieces fit together.

## Quick start

Python 3.9+. Only `verify_deliverable.py` needs a dependency (Pillow) and
poppler-utils for PDFs.

```bash
pip install -r requirements.txt
python3 -m unittest discover -s tests

# Wake check for the example bot. The example file has a fixed date, so it reports STALE
# until you stamp a copy of it.
python3 tools/state_check.py storefront-bot --root examples/bot-state

# Start your own fleet: one folder per bot under bot-state/
mkdir -p bot-state/my-bot && cp templates/STATE.md bot-state/my-bot/STATE.md
python3 tools/state_check.py --all

# Gate before a sign-in (exit 0 only when every source says US)
python3 tools/us_exit_check.py

# Gate before saying "done" on a PDF or image
python3 tools/verify_deliverable.py path/to/file.pdf
```

Configuration: `STATE_ROOT` (default `bot-state`), `STATE_TZ` (default `America/New_York`),
`OUTBOX_DIR` (default `outbox`).

## Repo layout

```
tools/        state_check.py, verify_deliverable.py, us_exit_check.py
tests/        unit tests for all three tools
templates/    STATE.md, working rules, hard rules, approval flow, routine template
examples/     a filled-in example STATE.md
sftp-drop/    hardened SFTP drop server setup
docs/         architecture notes
```

## What is not here

Bot instructions, chat history, credentials, account identifiers, hostnames and anything
personal. This repo holds only the generic, reusable parts.

## License

MIT. See [LICENSE](LICENSE).
