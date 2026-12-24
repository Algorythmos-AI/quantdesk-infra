# Decisions

The owner's decisions about QuantDesk's operation that the code, the compose files and the runbooks follow. Each
record says what was decided, when, by whom, why, and what it replaces. A runbook that a decision changes points
here; the record is the source, the runbook is the instruction.

## Form

One file per decision, `D-0NN-<short-name>.md`, where `D-0NN` is the organisation's decision id (the same series as
D-016 and D-030). Each record has:

- **Id, date, decided by.** The date is the day the owner decided, not the day the record was written.
- **Status.** `decided` (the code does not follow it yet), `in effect` (it does), or `superseded by D-0NN`.
- **Context.** What made a decision necessary.
- **Decision.** What was decided, in terms a reviewer can check against the code.
- **Supersedes.** The earlier decision it replaces, if any.
- **Consequences.** What changes, what it costs, and the pull requests that carry it.

## Rules

- **Records are the owner's.** Only the owner decides. A contributor may draft a record from the owner's written
  decision; it is merged only by the owner.
- **Append-only.** A record's decision is never rewritten after it is merged. Only its status line changes: to
  `in effect` when the code follows it, or to `superseded by D-0NN`, with a pointer to the new record. A changed
  decision is always a new record that names the one it supersedes.
- **Public.** This repository is public. A record holds no secret, no secret value, no account number, no host
  address, no symbol or price, and no detail of a defect that is not yet fixed.

## Index

| Id | Date | Decision | Status |
|---|---|---|---|
| [D-031](D-031-second-pager.md) | 2026-12-18 | Pushover joins Telegram for URGENT and ALERT pages (supersedes the 2026-12-05 paging decision) | decided |
| [D-032](D-032-paper-account.md) | 2026-12-19 | QuantDesk trades the owner's own paper account before the live key (amends D-030) | decided; amended 22 Dec 2026 New York (its last section) |
| [D-035](D-035-automatic-paper-arming.md) | the day the owner merges this record | The paper account may arm itself each trading night after one standing yes from the owner (amends D-030 and D-032, paper account only) | proposed, for the owner to accept |
