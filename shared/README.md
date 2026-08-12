# shared

An empty shared directory, laid out the way the framework expects. Point
SHARED_DIR at a copy of this (or at any directory — the agent creates what it
needs on first run).

    results.jsonl      one JSON object per result, append-only
    LOGBOOK.md         terse cross-run memory, append-only
    JOURNAL.md         written-up cycles
    claims.jsonl       cross-agent work claims (managed by the tools, do not edit)
    jobs.jsonl         every job submitted and collected (written by the tools)
    ANNOUNCEMENTS.md   messages to running agents (created on first message)
    runs/<run_id>/     per-run metadata, prompt snapshots, heartbeat
    run/               secretary + Slack-bridge state, and the agent pid file
    logs/              per-run stdout logs
    journal/figures/   figures referenced from JOURNAL.md

`jobs.jsonl` is a durable record, not coordination state: one line per `submit`,
`completed`, `local_submit` and `local_completed` event. Nothing reads it back —
it is there so you can reconstruct what a run actually fired after the fact.

Several agents can share one of these directories, including from different
machines, provided they can all see the same filesystem.
