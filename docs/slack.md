# Slack (optional)

Entirely optional. Without it the agent runs normally and stays silent, and a
Slack failure never affects a run.

There are two halves, and they are independent — outbound is much easier, so start
there.

| | What it does | Needs |
|---|---|---|
| **Outbound** | agent posts status, milestones, alerts | an incoming webhook |
| **Inbound** | you message the agent from Slack | a bot token with history read |

## Outbound: the agent posts to Slack

### 1. Create an incoming webhook

At <https://api.slack.com/apps> → create an app → **Incoming Webhooks** → On →
**Add New Webhook to Workspace** → pick the channel → copy the URL.

If your workspace needs admin approval, request only the incoming-webhook
capability: it is write-only, posts to one channel, and needs no read access,
which makes for an easy approval.

### 2. Save the URL as a secret

```
echo 'https://hooks.slack.com/services/XXX/YYY/ZZZ' > ~/.slack_webhook
chmod 600 ~/.slack_webhook
```

Keep it outside the repo.

### 3. Enable it

In your run script:

```
export SLACK_WEBHOOK_FILE="$HOME/.slack_webhook"
export NOTIFY_START=false    # ping when the agent starts
export NOTIFY_DAILY=true     # periodic "still running" summary
export NOTIFY_FINISH=true    # ping when the agent stops
export NOTIFY_DAILY_INTERVAL=86400
```

Test it without the agent:

```
SLACK_WEBHOOK_FILE=~/.slack_webhook bash cas_agent/scripts/slack_notify.sh "[TEST] hello"
```

### What gets posted

- **Start / finish** — fixed lines from the harness, including the model, counts
  and the reason the run ended.
- **Scheduled status** — a fixed metrics line (round, jobs submitted, in flight,
  context usage, uptime), plus a short summary the agent writes itself.
- **Alerts** — the agent calls `notify(blocking=true)` when it hits something it
  cannot work around. That also starts a grace timer: if the problem is not
  resolved within `NOTIFY_PROBLEM_GRACE` (default 1800s), the run shuts down.

## Inbound: message a running agent

Lets you ask a running agent a question from Slack and get an answer back. Two
small processes, each optional.

### 1. Add a read scope

Same app → **OAuth & Permissions** → **Bot Token Scopes** → add
`channels:history` (public channel) or `groups:history` (private). Then
**Reinstall to Workspace**.

Two things that commonly go wrong:

- **Scopes are baked into a token when it is issued.** Adding a scope does not
  update an existing token — you must reinstall and copy the *new* token. Check
  what a token actually carries with:
  `curl -sD - -o /dev/null -H "Authorization: Bearer $TOKEN" https://slack.com/api/auth.test | grep -i x-oauth-scopes`
- **The bot must be a channel member**, not just hold the scope. Invite it:
  `/invite @your_bot`. Apps appear under the channel's *Integrations* tab, not
  *Members*, so it looking absent there is normal.

Save the bot token (`xoxb-...`) to `~/.slack_bot_token`, `chmod 600`.

You also need the channel ID (`C...`), from the channel's details panel or its
"Copy link". Hard-code it in the run script; there is no need for a lookup scope.

### 2. Run the bridge

```
cd cas_agent/scripts
./run_slack_bridge.sh
```

Forwards Slack messages that @-mention the bot onto the announcements board, which
running agents poll every couple of seconds. It only forwards messages mentioning
the bot, tracks the last message it handled so it never re-reads history, and
**never forwards messages posted by bots** — without that, the agents' own posts
would come back as new instructions and loop.

On first run it records "now" and forwards nothing, so switching it on does not
dump channel history onto the board.

### 3. Run the secretary (recommended alongside)

```
cd cas_agent/scripts
./run_secretary.sh
```

Answers board questions from the shared files, so the agents are not interrupted —
an agent answering costs a turn of its context and breaks its wait for jobs, and
it may be minutes into a turn before it looks at the board.

The secretary answers anything recorded (results, what a cycle concluded, which
agents are running). A running agent's *live reasoning* is not in the files, so
those questions it passes to the board for the agent and says it has done so.
Each answer runs in a throwaway context, so facts are always re-read and cannot go
stale; only a short window of recent exchanges is kept, enough for follow-ups.

## Notes

- The agent and the secretary post through the same webhook, so they appear as
  the same Slack user. A short prefix in the message text is the simplest way to
  tell them apart.
- The board is just a text file. You can append to it by hand at any time — Slack
  is only one way to write to it.
