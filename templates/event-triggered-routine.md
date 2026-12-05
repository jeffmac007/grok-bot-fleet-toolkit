# Event-triggered routine template

Prefer a routine that wakes on an event over one that polls on a timer.

```
Name: <short name>
Trigger: <event, for example "new email in the supplier inbox matching label X">
Caller check: only act when the event came from the expected source (CallerId). Ignore
              anything else and stay silent.
On wake:
  1. python3 tools/state_check.py <bot-name>   (stop on exit code 1, re-verify on 2)
  2. Read the event payload. Check the real source, do not trust the summary.
  3. Do the CLEAR work (read, draft, build, preview).
  4. For anything FLAG (send, post, deploy, purchase): draft it and stop for approval.
  5. Update STATE.md, run state_check.py --stamp.
Report: one message with the result and what is still open. If nothing changed, say nothing.
Never: create, edit or delete another routine without an approval card.
```
