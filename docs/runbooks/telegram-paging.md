# Paging through Telegram (owner runbook)

Since 2026-12-05 every QuantDesk page goes to the owner's Telegram, from a bot the owner creates (owner decision:
Telegram replaces ntfy, no ntfy fallback). Two secrets carry it:

| Secret Manager name | What it is | Rendered for |
|---|---|---|
| `qd-telegram-bot-token` | the bot's token from @BotFather, `<digits>:<secret>` | api, execution, market-data, host |
| `qd-telegram-chat-id` | the id of your private chat with the bot, a number | api, execution, market-data, host |

Who sends: api (its own pages and the engines' relayed ones), execution and market-data through the egress proxy
(`api.telegram.org` is on their allowlist and nobody else's), and the host's `qd-alert@`, `qd-deploy`, `qd-kill`
and `qd-rollback` directly. The engines have no egress and page through the api. healthchecks.io's dead-man alerts
reach Telegram through healthchecks.io's own Telegram integration, set up in its web UI
([../../monitoring/healthchecks.md](../../monitoring/healthchecks.md)); that is not this bot.

Never write the bot's name, its token or the chat id in this repository, an issue, a chat or a browser address bar.
They go in your password manager and in Secret Manager only.

## What a page looks like

```
QuantDesk URGENT: execution failed
systemd reports qd-execution.service failed. Check: journalctl -u qd-execution.service and sudo qd-status.
```

The first word after `QuantDesk` is the priority: **URGENT** (5: trading-critical), **ALERT** (4: a job failed),
**NOTICE** (3: a refusal), **INFO** (1-2: summaries, sent silently). Pages are plain text built from fixed words:
never a symbol, price, quantity, account number or host name.

Telegram has no priority that breaks through Do Not Disturb. If URGENT pages must reach you during a Focus mode,
allow Telegram in that Focus (iPhone: Settings → Focus → the mode → Apps → add Telegram), and keep notifications on
for the bot's chat.

## 1. Create the bot

1. In Telegram, open **@BotFather** (the verified account with the blue tick) and send `/newbot`.
2. Display name: anything (for example "QuantDesk pages"). Username: must end in `bot`; pick one that is not
   easy to guess.
3. BotFather answers with the token. Save it in your password manager as **"QuantDesk Telegram bot token"**.
4. Still in @BotFather: `/setjoingroups` → choose the bot → **Disable**, so nobody can add it to a group.
5. Open the new bot's chat and press **Start** (or send `/start`). A bot cannot message someone who has never
   started it; until you do, every page is refused.

## 2. Get the chat id

On the Mac, in Terminal. The token is typed at a hidden prompt and goes to curl on stdin, never into a URL you can
see or into the shell history:

```bash
read -rs -p "bot token: " T; echo
printf 'url = "https://api.telegram.org/bot%s/getUpdates"\n' "$T" | curl -fsS -K - | python3 -m json.tool | grep -A3 '"chat"'
unset T
```

The block under `"chat"` with `"type": "private"` holds your chat id (`"id": 123456789`, a positive number). Save
it as **"QuantDesk Telegram chat id"**. If nothing is printed, send the bot any message and run it again
(Telegram keeps a bot's unread messages for 24 hours).

## 3. Test the pair

```bash
read -rs -p "bot token: " T; echo; read -r -p "chat id: " C
printf 'url = "https://api.telegram.org/bot%s/sendMessage"\ndata-urlencode = "chat_id=%s"\n' "$T" "$C" \
  | curl -fsS -K - --data-urlencode "text=QuantDesk NOTICE: test page" | grep -o '"ok":true'
unset T C
```

It prints `"ok":true` and the phone shows "QuantDesk NOTICE: test page". `curl: (22) ... 403` means step 1.5 (Start)
was skipped; `400` means the chat id is wrong; `401` or `404` means the token is wrong.

## 4. Add the two secrets

In Cloud Shell, with `add_secret` from [../../gcp/project-bootstrap.md](../../gcp/project-bootstrap.md) section 4
(it prompts, echoes nothing and grants the host's service account read access):

```bash
add_secret qd-telegram-bot-token
add_secret qd-telegram-chat-id
```

Both are `required` in [../../secrets/manifest](../../secrets/manifest): until both have a version,
`qd-render-secrets` renders nothing and changes nothing (it fails closed). So add them **before** the first deploy of
this change. The old `qd-ntfy-topic` is no longer read: if it exists in Secret Manager, delete it
(`gcloud secrets delete qd-ntfy-topic`), delete its password-manager entry, and unsubscribe the ntfy app.

## 5. On the host (once P1 is up)

```bash
sudo qd-render-secrets
sudo bash -c '. /usr/local/sbin/qd-lib.sh; qd_page "test page" "Paging test from the host." 3'
```

The phone shows "QuantDesk NOTICE: test page". Then restart api, execution and market-data so they read the new
files (a running container keeps the old ones: [secret-rotation.md](secret-rotation.md) step 4).

## Rotation

When the token may have been exposed: @BotFather → `/revoke` → the bot → a new token. Add it as a new version of
`qd-telegram-bot-token` (`add_secret qd-telegram-bot-token`), `sudo qd-render-secrets`, restart the three services,
and repeat step 5's test. The chat id does not change.
