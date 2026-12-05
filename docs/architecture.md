# Architecture

A small fleet of single-job bots, one coordinator, and a handful of boring scripts that keep
them honest. Everything here exists because a bot once did the wrong thing confidently.

## One bot per lane

Each bot has exactly one job: a storefront bot, a catalog and pricing bot, a bookkeeping bot,
a social growth bot, a job search bot, a homelab bot, a calendar bot, and so on. A bot that
gets work outside its lane hands it to the owner bot. A coordinator bot (the "big brain")
takes anything that has no clear owner and routes it. Narrow lanes keep memory small, make
mistakes easy to attribute, and let each bot's rules be short.

## STATE.md per bot

Chat memory drifts. A plain file does not. Every bot has `<state root>/<bot>/STATE.md` with
fixed sections (see `templates/STATE.md`): wake summary, verified facts (dated), open items,
files, accounts (no passwords), decisions by the owner (dated, in the owner's words), do not
redo, and unverified. The file wins over the bot's memory.

`tools/state_check.py` is the wake and stamp tool:

- At wake it checks the file exists, has every section, has a valid `Updated:` line, is not
  stale (default 36 hours), lists only paths that exist, and contains no secret-looking
  values (long digit runs, SSN or EIN shapes, `token=` style assignments, bearer tokens).
- Exit 0 is fine, 1 is a problem, 2 is stale (re-verify before relying on it).
- At the end of every task the bot updates the file and runs `--stamp` to refresh the time.
- `--all` prints one line per bot, so the coordinator can see the whole fleet at once.

## verify_deliverable before "done"

`tools/verify_deliverable.py` is the gate before a bot tells the owner a file is finished. It
checks that the file exists, is not empty, and is not reached through a symlink, renders every
page (PDF) or the image to PNG, rejects blank renders, and builds a flattened PDF from those
PNGs so it opens the same on a phone. It prints proof lines the bot pastes into its reply.

Surface-sweep rule (for anything with more than one place it shows up, such as a storefront
change): the work is not done until every touched surface has been checked in a real browser
at desktop and phone widths. Product page, collection grid, search, quick add, home page
cards, cart. A single page that looks right is not evidence about the others.

## US-exit-IP gate before sign-ins

Some accounts flag or lock when a login comes from an unexpected country, and a bot can sit
behind a VPN or a different network without anyone noticing. `tools/us_exit_check.py` asks
five independent geolocation services for the shell's exit country. Only unanimous US passes;
disagreement is treated as not-US. The browser can exit differently from the shell, so browser
tasks also open a trace page and require `loc=US`.

## CLEAR and FLAG working rules

`templates/working-rules.md` splits every action in two. CLEAR work (reading, drafting,
building, previews, reversible edits to its own files) is done without asking. FLAG work
(sends, posts, deploys, purchases, filings, calls, deleting data, new routines, changes to
another bot) stops and waits for the owner's own words. This removes both "want me to?" noise
and unapproved side effects.

## Approval cards for rule changes

Rules, profiles and routines change only with the owner's tap in the owning bot's own chat.
The designer writes the change to a file, points the owning bot at it, and the owning bot
shows the card. See `templates/approval-card-flow.md`. A relayed approval from another bot is
never an approval.

## Event-triggered routines

Routines wake on events (a new message, a file arriving, a status change) rather than polling.
Each one checks who triggered it, runs the state check, does the CLEAR work, drafts the FLAG
work, updates state and reports once. See `templates/event-triggered-routine.md`.

## Hardened SFTP drop

Suppliers push product feeds to a chrooted, SFTP-only folder on a small hardened server (key
auth preferred, no shell, no forwarding, firewall on 22 only, fail2ban, auto-updates). A bot
watches `incoming/` read-only and reports. See `sftp-drop/`.

## What is deliberately not in this repo

Bot instructions, chat transcripts, credentials, account identifiers, hostnames, personal and
family details, and anything about the owner's private business data. The tools and templates
here are the generic parts.
