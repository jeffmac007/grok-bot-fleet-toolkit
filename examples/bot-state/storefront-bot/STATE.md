# STATE: storefront-bot (keeps the example shop's product pages accurate)
Updated: 2026-01-10 08:00 ET
Max age hours: 36
Read at every wake: run `python3 tools/state_check.py storefront-bot --root examples/bot-state`. Update at the end of every task, then run it with --stamp.

## Wake summary
- Product pages for the spring collection are live and checked at desktop and phone widths.
- Fit-line text is missing on collection cards (found 2026-01-09, not fixed yet).
- Nothing is waiting on the owner.

## Verified facts
- 2026-01-09: product page and cart render at 1280 and 390 pixel widths, checked in a real browser, screenshots in the outbox folder.
- 2026-01-09: collection cards do not show the fit line, checked in a real browser.

## Open items
- 2026-01-09: add the fit line to collection cards, owner: storefront-bot, next step: draft the theme edit and show the preview.

## Files
- `examples/bot-state/storefront-bot/STATE.md`

## Accounts and logins
- The store admin is reached through the store connector. No passwords are kept here.

## Decisions by owner
- 2026-01-09 9:00 AM ET: "Drafts and previews are fine, ask before anything goes live."

## Do not redo
- Do not call a storefront change done until every touched surface is checked in a real browser.

## Unverified
- Whether the quick-add drawer shows the fit line (not opened yet).
