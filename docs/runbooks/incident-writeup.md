# Incident write-up (template)

Blameless: the write-up asks what the desk, the runbooks and the checks made easy or hard, never who was at fault.
A person acting on what they could see at the time acted reasonably; the fix goes into the system, not into a person.

**This file is the empty form only.** A filled copy is RESTRICTED: it names times, amounts, orders and positions, so
it goes to `quantdesk-research` ([incident.md](incident.md), section 4), never to this repository, an issue, a pull
request or a page. Copy the headings below; leave none out, write "none" where nothing applies.

Required: for any loss outside the model, any reconcile mismatch, any URGENT page, and any use of
`--override-window`. Written the same day; finished before the next arming.

---

## Summary

- Incident id:
- Date (New York) and times (UTC) of the first sign, the first page, the first owner action, the end:
- Pages received (tier and code, from [alert-tiers.md](alert-tiers.md)):
- Was trading armed? Were positions open?
- Kill states set and cleared (who, when):
- Override of the deploy window used (reason code), if any:
- Cost in dollars, if any, and whether it was inside the model:

## Timeline (UTC)

One line per event: what happened, what the desk did by itself, what the owner did, what the owner saw at that
moment.

## What the desk did by itself

The automatic actions (disarm, entries off, cancels, stops, retries) and whether each did what its runbook says.

## Cause

The chain from the first fault to the page. State what is known and what is assumed, separately.

## What helped, what got in the way

The pages, runbooks, checks and tools: which were clear, which were missing, late, noisy or wrong.

## Actions

| Action | Repository | The test that fails without it | Owner of the change | Done (pull request) |
|---|---|---|---|---|

Every lesson becomes a named test in the repository that owns the cause. A runbook change is an action too.

## Before the next arming

- [ ] The fix merged and deployed outside a session.
- [ ] The reconciliation clean.
- [ ] The kill cleared by the owner (console `kill_clear`).
- [ ] [alert-tiers.md](alert-tiers.md) and [incident.md](incident.md) changed if a page or an action was missing.
