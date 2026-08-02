# shared

An empty shared directory, laid out the way the framework expects. Point
SHARED_DIR at a copy of this (or at any directory — the agent creates what it
needs on first run).

    results.jsonl      one JSON object per result, append-only
    LOGBOOK.md         terse cross-run memory, append-only
    JOURNAL.md         written-up cycles
    claims.jsonl       cross-agent work claims (managed by the tools, do not edit)
    ANNOUNCEMENTS.md   messages to running agents (created on first message)
    runs/<run_id>/     per-run metadata, prompt snapshots, heartbeat
    logs/              per-run stdout logs
    journal/figures/   figures referenced from JOURNAL.md

Several agents can share one of these directories, including from different
machines, provided they can all see the same filesystem.
