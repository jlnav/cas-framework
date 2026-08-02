# Systems — where and how runs are hosted

This file describes *where* work runs. It does not describe the method (that is
`prompt.md`) or the specific run you want (that is the user prompt).

**config.json is authoritative for all resource values.** Endpoints, queues, node
counts, walltime and concurrency limits live there. This file explains what the
systems are; it never restates the numbers. When a value matters, read it from
`config.json`.

# The split: local agent, remote work

- The **agent runs locally** — a workstation, a login node, or a small VM. It
  does not need to run on the HPC system.
- **Remote jobs** run on the compute system via **Globus Compute**. `submit_job`
  routes to whichever system the `SYSTEM` environment variable selects; you do
  not name a system yourself.
- If the task provides a **local comparator**, it runs on the agent's own host at
  no cost to the compute allocation.

# Available systems

Systems are defined in `config.json` under `systems`; `SYSTEM` picks one. Each has
an endpoint, a `target` block handed to the job, and one or more named **buckets**
— resource shapes (node count, queue, walltime). A task may route a job to a
particular bucket; otherwise the first is used.

# Shared area

`results.jsonl`, `LOGBOOK.md`, `JOURNAL.md`, `claims.jsonl`, run directories and
logs live in the shared directory (`SHARED_DIR`). Agents coordinate only through
this one area, so several can run at once — on different machines if the
directory is shared between them.
