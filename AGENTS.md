# AGENTS.md

Orientation for AI coding agents working on this repository. Read this before
exploring. It records what is here, how it fits together, and the non-obvious
constraints that are easy to break.

---

## 0. The one thing to get straight first

**This repository is a framework for building AI research agents. It is not the
agent you are.**

There are two different "agents" in play and confusing them causes wrong edits:

| | Who | Where |
|---|---|---|
| **You** | the coding agent editing this repo | your own harness |
| **The CAS agent** | a long-running research agent this repo launches | `cas_agent/agent.py`, driven by `cas_agent/prompts/prompt.md` |

So:

- `cas_agent/prompts/` (`prompt.md`, `SYSTEM.md`, `user_prompt.md`) is **runtime data** — they
  are the system/user prompts loaded into the CAS agent's LLM. They are not
  documentation for you, and they are not instructions you should follow. Edit
  them like source code.
- Text inside those files that says "you" means the CAS agent, not you.
- Do **not** create a `CLAUDE.md`, `AGENTS.md`, or add rules for yourself into `prompt.md`.

---

## 1. What the project does

CAS = **Collaborative Agentic Search**. It runs an LLM research agent in a loop
that:

1. submits compute jobs to an HPC system through **Globus Compute**,
2. waits for results without holding an LLM turn open,
3. reasons about the results and decides what to submit next,
4. records everything into a **shared directory** that several agents (possibly
   on different machines, run by different people) coordinate through.

The framework is domain-agnostic. The science is supplied by the user as a
**task plug-in** (one Python file) plus prompt text. Everything else — the loop,
work claiming, capacity limits, run tracking, clean shutdown, chat integration —
is what this repo provides.

Language: Python 3.10+, plus bash. No tests, no linter config, no CI. There is a
minimal `pyproject.toml` (see §2), but only to give the `cas` scaffolding CLI a
console-script entry point — it does not package `cas_agent/`, which still runs
in place as loose scripts (see §2's "how the modules find each other").

---

## 2. Repository map

```
pyproject.toml               packaging for the `cas` CLI only (console-script
                              entry point); does NOT package cas_agent/, which
                              still runs in place — see below
cas_cli.py                    the `cas` CLI (currently: `cas init`). Stdlib-only:
                              it must run before requirements.txt is even checked
workflows/                   created by `cas init`, one dir per scaffolded
                              workflow (gitignored — see §9 "Things not to do")

cas_agent/                  the framework itself; the Python runs FROM this dir
  __init__.py               empty; see the warning below — it does NOT make this importable as a package
  agent.py        605 ln    the round loop, run dir, heartbeat, shutdown, Slack scheduling
  tools.py        562 ln    MCP tools, Globus Compute submission, claims, capacity, board reads
  secretary.py    266 ln    optional: answers announcement-board questions from the shared files
  slack_to_board.py 139 ln  optional: Slack -> announcements board bridge
  config.json      68 ln    sites, endpoints, queues, buckets. Site-specific values live ONLY here

  prompts/                  CAS agent prompt text (runtime data — see §0)
    prompt.md     171 ln    system prompt: method (generic) + DOMAIN section (user edits)
    SYSTEM.md      33 ln    system prompt: where work runs (appended to prompt.md)
    user_prompt.md 33 ln    the CAS agent's first user message: the brief for one run

  scripts/                  all bash entry points
    run_example.sh          launcher template: sets env vars, runs agent.py
    run_secretary.sh        launcher for secretary.py
    run_slack_bridge.sh     launcher for slack_to_board.py
    list_agents.sh          read-only: which runs are live / --all for history
    kill_agent.sh           list, or --drain / --now a run
    slack_notify.sh         post one message to a Slack incoming webhook
    sync_shared.sh          optional: Globus Transfer push of the shared dir (placeholders inside)

example/                    a worked, runnable task plug-in
  task.py                   THE reference implementation of the task contract
  mpi_pi.py                 the toy MPI program task.py invokes on the cluster

endpoints/                  Globus Compute endpoint templates (live on the COMPUTE system)
  polaris_pbs/user_config_template.yaml.j2
  slurm/user_config_template.yaml.j2
  README.md                 how config.json user_config maps onto {{ template vars }}

shared/                     template of the shared coordination directory (mostly empty)
docs/                       setup.md, writing_a_task.md, slack.md, globus_transfer.md
README.md                   the user-facing entry point
```

### How the modules find each other

`agent.py` does `import tools` as a **sibling module**, not
`from cas_agent import tools`. So `agent.py` must be run with `cas_agent/` as the
working directory. `python3 -m cas_agent.agent` from the repo root fails with
`ModuleNotFoundError: No module named 'tools'` — the empty `cas_agent/__init__.py`
does not change this, because `-m` puts the repo root on `sys.path`, not
`cas_agent/`. Either run it as a script from inside `cas_agent/`, or convert every
intra-package import at once. Do not do half of it.

Every path in the Python is built from
`SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))`, which is `cas_agent/`
for all four modules. Nothing is resolved from the process's cwd, so moving a
*file* silently breaks its loader while everything still compiles.

---

## 3. Runtime architecture

### The three long-lived processes

Only the first is required.

1. **`agent.py`** — the research agent. One per (SYSTEM, ROLE). Runs in tmux.
2. **`secretary.py`** — optional. Polls the announcements board, answers factual
   questions from the shared files in a *throwaway* one-shot LLM context so
   research agents are not interrupted.
3. **`slack_to_board.py`** — optional. Polls Slack, appends @-mentions to the
   board. Pure stdlib HTTP; no Slack SDK.

### The round loop (`agent.py:428`)

One `ClaudeSDKClient` session lives for the whole run, so the LLM keeps its
context across every round. Each round:

```
check agent-flagged problem grace  ->  maybe post scheduled Slack status
  ->  check for a `stop` file (wind-down)
  ->  check announcements board for NEW lines
  ->  client.query(prompt); drain the turn
  ->  decide: wind down? finalize? idle? otherwise ->
  ->  BLOCKING WAIT in a thread executor until a job future completes
      (polling the board every ANNOUNCE_POLL=2s so messages arrive fast)
  ->  set next round's prompt (CONTINUE / EXPLORE / WINDDOWN / FINALIZE /
      announcements / backend-problem / report)
```

The prompt for the next round is a **single mutable variable**. Note the
comment at `agent.py:450`: on wind-down the prompt is *replaced*, not prepended,
because a queued CONTINUE prompt would contradict the wind-down instruction.
Preserve that distinction if you touch prompt selection.

The wait runs via `loop.run_in_executor(None, tools.wait_for_any, ...)` so the
asyncio loop stays free — that is what keeps `_heartbeat_loop()` ticking during
a multi-minute LLM turn (`agent.py:270`).

### Job submission (`tools.py`)

`submit_job` is an MCP tool built from the task plug-in's `JOB_DESC` /
`JOB_SCHEMA` at import time (`tools.py:346`). It fires a Globus Compute future
and returns immediately with a `job_id`. It refuses submission when any of:

- wind-down requested (`_stop_requested`)
- `CAS_MAX_SUBMITS` total-jobs cap reached
- `max_concurrent` for this system reached
- the same `job_key` is already in flight in this process
- another agent holds the claim on that `job_key`

`get_completed_jobs` is non-blocking; it harvests done futures, releases their
claims, and returns them plus the still-pending list.

The MCP tool set is **dynamic**: `submit_local` / `get_local_completed` only
exist if the task plug-in defines `local_fn` (`tools.py:548` and
`tools.tool_names()`). If you add a tool you must add it in **both** places.

---

## 4. Invariants you must not break

These are load-bearing. Each one has a comment in the source explaining it;
if you change the behaviour, update the comment and the matching doc.

### 4.1 `remote_fn` is shipped **by source**, not by reference

`tools.py:308` sets `ComputeSerializer(strategy_code=AllCodeStrategies())`. The
worker receives only the text of `remote_fn`. It has **no** module imports, no
globals, no sibling functions.

Therefore, in any task plug-in:

- every `import` goes **inside** `remote_fn`
- `remote_fn` calls nothing else defined in the file
- every path comes in via the `target` dict, never a module constant

`local_fn` is exempt — it runs in-process on the agent host.

Symptom of violating this: a confusing `NameError` on the worker only.

### 4.2 Liveness is a **recent heartbeat**, never a marker file

`runs/<run_id>/heartbeat` holds a unix timestamp, rewritten every 30s. A run is
"running" only if `now - heartbeat <= 300`. This is deliberate: a marker file
would survive `kill -9` and report a dead agent as alive. Do not replace it
with a PID check or a lock file.

The 300s threshold exists in three places: `STALE_AFTER` in
`scripts/list_agents.sh:14` and `scripts/kill_agent.sh:26`, and
`AGENT_ALIVE_WITHIN` (default 300) in `secretary.py:43`. This is accepted
duplication, not an oversight — the two shell scripts are deliberately
standalone so an operator can copy either one to another machine and run it
against a shared directory with nothing else present. Keep the three values
consistent by hand; if you change one, change all three.

### 4.3 Run directories are permanent history

`shared/runs/<run_id>/` is **never deleted** (`agent.py:208-213`). It holds
`meta.json`, a snapshot of the three prompt files as they were at launch, the
heartbeat, and the `stop` file. The prompt snapshot is what makes a past result
reproducible after prompts change.

The snapshot (`_start_run_dir`, `agent.py:250`) copies from `PROMPTS_DIR` but
writes flat into `RUN_DIR` (`RUN_DIR/prompt.md`, not `RUN_DIR/prompts/prompt.md`)
— `shutil.copy2` does not create destination directories, and its `except` there
only prints `(ignored)`, so a path change here can silently drop the snapshot
with no error. Keep the destination flat, or make the destination directory
first.

The `stop` file lives *inside* the run dir on purpose, so a restarted agent
(new `run_id`, new dir) can never inherit a stale stop request.

### 4.4 Shared data files are append-only

- `results.jsonl` — one JSON object per line. Corrections are **new lines**.
- `LOGBOOK.md` — terse cross-run memory, append-only.
- `JOURNAL.md` — one section per completed cycle, append-only.
- `claims.jsonl` — append-only event log (`claimed` / `done`), never rewritten.
  Current state is *derived* by replaying it in `_active_claims()`
  (`tools.py:171`). Never hand-edit it.
- `ANNOUNCEMENTS.md` — append-only. `secretary.py:154` explains why it appends
  an `[answered by secretary]` marker rather than editing the handled line in
  place: the Slack bridge appends to the same file concurrently, and a
  read-modify-write would drop a message that arrived mid-write.

### 4.5 Claim locking

`_try_claim` (`tools.py:196`) uses `fcntl.flock` on a separate `claims.lock`
file. This is POSIX advisory locking — it works on a shared POSIX filesystem
but is **not** reliable over all network filesystems. Do not "improve" it into
something that assumes a database or a central controller; the design goal is
explicitly no central controller.

Claims expire after `CLAIM_STALE_SECONDS` (6h) so a crashed agent does not
block work forever.

### 4.6 The announcements board is **polled**, not watched

`tools.read_announcements()` (`tools.py:281`) documents why: the board may be
written from another host onto a shared filesystem, where inotify does not
reliably fire.

`_new_board_lines()` (`agent.py:157`, mirrored in `secretary.py:145`) returns
only lines appended since the last look, falling back to the whole board if it
was edited rather than appended. Without this, any board change re-delivers
every old message and the agent re-acts on things it already handled.

Two anti-loop rules exist and must be preserved:
- the secretary skips lines starting with `RELAY_PREFIX` or `ANSWERED_PREFIX`
  (its own writing) — otherwise it answers itself forever (`secretary.py:241`);
- the Slack bridge never forwards messages with a `bot_id` or `subtype` —
  otherwise the agents' own Slack posts return as new instructions
  (`slack_to_board.py:72`).

### 4.7 Wind-down always drains; it never orphans jobs

`request_stop()` only refuses *new* submissions. Collection is unaffected. The
loop then keeps running until `jobs_in_flight() == 0`, and only then grants up
to `MAX_FINALIZE_ROUNDS = 2` extra turns so the agent can write the journal and
LOGBOOK before the process exits (`agent.py:479`).

`--drain` (writes the `stop` file) is the supported stop path and works from any
host that can see the shared directory. `--now` sends SIGTERM, abandons
in-flight jobs, and refuses to run cross-host without `--force`.

SIGTERM is explicitly trapped (`agent.py:394`) by cancelling the main task,
because the default SIGTERM disposition would skip the `finally` block and lose
the meta.json update and the finish notification.

### 4.8 Slack is always best-effort

Every Slack path is wrapped in a bare `except` and ignored. `slack_notify.sh`
exits non-zero when no webhook file exists and callers ignore that. A Slack
failure must never affect a run. Keep it that way.

### 4.9 `finally` ordering in shutdown

`agent.py:575` writes `meta.json` and removes the heartbeat **before**
`shutdown_executor()`, because shutting down the local executor can block on a
long-running local job. If ordered the other way, a crash there would leave the
run frozen as `status: running` forever.

---

## 5. The task plug-in contract

The single extension point. One file, loaded by module name from a directory on
`sys.path` (`tools.py:63-67`). `example/task.py` is the reference; read it
before writing or reviewing one.

```python
JOB_DESC   : str                 # prompt text the agent reads about the job
JOB_SCHEMA : dict                # {"name": type} — the MCP tool's arg schema
def job_key(args) -> str         # stable identity; used for claims + dedup
def remote_fn(args, target)      # runs on the cluster; SELF-CONTAINED (see 4.1)

# optional
def bucket_for(args) -> str      # name of a bucket in config.json
LOCAL_DESC, LOCAL_SCHEMA
def local_fn(args)               # cheap comparator on the agent host
def preflight() -> list[str]     # task's own startup checks; returns problems
```

A task's `preflight()` is merged into the agent's own startup checks at
`agent.py:294`; a raise there is caught and reported as a problem. Documented in
`docs/writing_a_task.md` under "preflight".

`job_key` must be stable and must contain nothing incidental (no timestamp, no
run id) — otherwise every submission looks like new work and both dedup and
claiming stop working.

`remote_fn` should return `{"error": "..."}` with context rather than raising.
An exception is caught and reported, but a deliberate message is far more
useful to the LLM deciding whether to retry.

---

## 6. Configuration

### `config.json`

Authoritative for all site-specific values. Never hard-code an endpoint, queue,
node count, or walltime anywhere else.

```
systems.<name>
  endpoint          Globus Compute endpoint UUID
  ppn               processes per node
  max_concurrent    agent-side cap on jobs queued/running at once
  target            dict handed VERBATIM to remote_fn; put every remote path here
  buckets.<name>
    num_nodes       used to compute target["nranks"] = num_nodes * ppn
    user_config     passed to Executor(user_endpoint_config=...)
```

Critical, and easy to get wrong: the keys inside `user_config` are **not**
scheduler keys. They are whatever `{{ variables }}` the endpoint's
`user_config_template.yaml.j2` declares, on the compute machine. The two must
be kept in step. See `endpoints/README.md`.

Also: `{{ walltime|default("00:30:00") }}` in a template is a **fallback, not a
ceiling**. Enforced limits must be hard-coded or clamped in the template, not
expressed in `config.json`.

`buckets` is ordered; `_default_bucket` is simply the first key
(`tools.py:47`). Reordering the JSON changes runtime behaviour.

### Environment variables

Set in the `run_*.sh` launchers. Read at import time.

| Var | Default | Used by | Meaning |
|---|---|---|---|
| `SYSTEM` | `example` | agent, tools | which `config.json` systems entry |
| `ROLE` | `both` | agent, tools | free text; meaning defined by `prompt.md` |
| `SHARED_DIR` | script dir | all | the shared coordination directory |
| `TASK_DIR` | `../example` | tools | directory holding the task module |
| `TASK_MODULE` | `task` | tools | module name inside `TASK_DIR` |
| `CONFIG_FILE` | `config.json` | tools | relative to `cas_agent/` |
| `USER_PROMPT_FILE` | `user_prompt.md` | agent | swap the per-run brief |
| `PROMPTS_DIR` | `cas_agent/prompts` | agent | point at a workflow's own prompts/ dir (set by `cas init`-generated `run.sh`) |
| `CAS_MAX_SUBMITS` | `60` | tools | total remote jobs per run (hard backstop) |
| `CAS_MAX_RUNTIME` | unset | agent | wallclock seconds; unset = no limit |
| `CAS_STALL_LIMIT` | unset | agent | cap on a no-progress wait; unset = wait forever |
| `CLAIM_STALE_SECONDS` | `21600` | tools | 6h claim expiry |
| `ANNOUNCE_POLL` | `2` | agent | board poll interval during a job wait |
| `SLACK_WEBHOOK_FILE` | `~/.slack_webhook` | slack_notify.sh | outbound |
| `NOTIFY_START` / `NOTIFY_DAILY` / `NOTIFY_FINISH` | `false`/`true`/`true` | agent | |
| `NOTIFY_DAILY_INTERVAL` | `86400` | agent | seconds between scheduled statuses |
| `NOTIFY_PROBLEM_GRACE` | `1800` | agent | shutdown delay after `notify(blocking=true)` |
| `SECRETARY_POLL` | `10` | secretary | |
| `AGENT_ALIVE_WITHIN` | `300` | secretary | heartbeat freshness |
| `SLACK_CHANNEL`, `SLACK_BOT_TOKEN_FILE`, `SLACK_BOT_NAME`, `SLACK_FETCH_POLL` | — | bridge | inbound |

`CAS_STALL_LIMIT` defaulting to "wait forever" is intentional: an HPC queue wait
of many hours is normal and must not be mistaken for a hang. Health is judged by
`backend_trouble()` instead (`tools.py:120`), which returns a problem only when
the endpoint is offline or **all** in-flight tasks have failed — a slow queue is
explicitly healthy.

---

## 7. Naming collisions to be careful about

The word "SYSTEM" is overloaded three ways. Read carefully before editing:

- `SYSTEM` env var — selects a `config.json` entry.
- `SYSTEM.md` — a prompt fragment describing *where work runs*, appended to
  `prompt.md` to form the CAS agent's system prompt (`agent.py:352`).
- "system prompt" — the LLM concept.

Similarly, `shared/run/` (secretary + Slack-bridge state, and the agent's pid
file) is a different directory from `shared/runs/` (per-run history). Both
exist.

---

## 8. Deliberate oddities, and one real gap

Things that look like defects and are not. Verified against the source. Do not
"tidy" any of these as part of an unrelated change — each was looked at and
kept on purpose.

- **`stop_is_requested()` (`tools.py:234`) has no in-repo callers.** Kept as the
  read side of `request_stop()`: `_stop_requested` is module state, and callers
  outside `tools.py` must ask for it rather than reach in. `agent.py` happens to
  track wind-down with its own local `stopping` variable instead.
- **The pid file is written and never read.** `agent.py:381-387` writes
  `shared/run/agent_<SYSTEM>_<ROLE>.pid` and the `finally` block removes it;
  nothing in this repo reads it (`kill_agent.sh` takes the pid from the run's
  `meta.json`, which also records the host, so it is safe cross-machine). It is
  kept for external tooling that may watch for it. Do not start depending on it
  internally — it is absent after a clean exit and stale after a crash, which is
  precisely why liveness is the heartbeat (§4.2).
- **`meta_get`, `describe`, and `is_running` are byte-for-byte duplicated**
  between `list_agents.sh` and `kill_agent.sh`, as is `STALE_AFTER=300`. This is
  intentional: both scripts are standalone so an operator can copy either one
  alone to another machine and run it against a shared directory. Factoring them
  into a sourced helper would break that. Edit both together.
- **`sync_shared.sh` ships with placeholder UUIDs** (`00000000-...`) and paths.
  `config.json` does too. They are templates.

The real gap:

- **No test suite.** There is no `tests/`, no linter config, and no CI. §9
  describes what verification is actually possible. Do not add comments implying
  tests exist.

---

## 9. Working in this codebase

### Verifying a change

There is no test suite, no linter, and no CI. Running the real thing requires a
live Globus Compute endpoint and an authenticated `claude` CLI, which you will
not have. So:

```bash
# syntax / import sanity (tools.py imports at module scope, so this exercises
# config loading and task-plugin loading too)
python3 -m py_compile cas_agent/*.py example/*.py cas_cli.py

cd cas_agent && python3 -c "import tools; print(tools.tool_names())"   # needs deps installed

bash -n cas_agent/scripts/*.sh          # shell syntax check
python3 -m json.tool cas_agent/config.json > /dev/null

# cas init end to end (no deps/endpoint needed to exercise the scaffolding
# itself; requirement checks will fail without claude-agent-sdk installed)
printf 'y\n<uuid>\nmyworkflow\n' | python3 cas_cli.py init
```

`agent.py`'s `preflight()` (`agent.py:284`) is the real gate: it validates the
task contract, `SHARED_DIR` existence and writability, `SYSTEM.md`, and endpoint
online status, then `sys.exit(1)` with a list of problems. Extend it rather than
adding checks scattered through the loop.

Say plainly when you cannot verify something end to end. Do not claim a change
works because it parses.

**Line references in this file drift.** Every `file.py:NN` below and above is a
hand-maintained pointer, and inserting a line anywhere above one invalidates it
silently. If you add or remove lines in `agent.py`, `tools.py`, `secretary.py`
or `slack_to_board.py`, re-check the references to that file here before you
finish — grep this file for its name.

### Code style, as actually practised here

The existing code has a strong and consistent style. Match it.

- **Comments explain *why*, at length, and often pre-empt a plausible "fix".**
  See `agent.py:230` (heartbeat vs marker file), `agent.py:157` (new board
  lines), `tools.py:281` (poll vs inotify), `scripts/sync_shared.sh:70` (why the pull is
  commented out). This is the codebase's main asset. When you change such code,
  update its rationale comment; when you add non-obvious code, write one.
- Module docstrings describe purpose *and* usage.
- Failures in optional paths are swallowed with a printed
  `(ignored)` note, never raised.
- Standard library only, plus `claude-agent-sdk` and `globus-compute-sdk`.
  `requirements.txt` lists three lines and two commented optionals. Do not add
  a dependency casually.
- Bash scripts: `set -euo pipefail`, a usage comment block at the top, and a
  `cd` at the top that lands the script wherever its relative paths assume
  (`cas_agent/` for the `run_*.sh` launchers, since agent.py/secretary.py need
  it as their cwd; `$(dirname "$0")` for the standalone read-only scripts).
- Prose in docs and prompts uses en-dashes and British-ish spelling
  ("hypothesise", "behaviour") in places. Match the surrounding file.

### Docs are tightly coupled to code — keep them in step

| If you change | Also update |
|---|---|
| the task contract in `tools.py` | `docs/writing_a_task.md`, `example/task.py` docstring, `preflight()` |
| `config.json` shape | `docs/setup.md` §3, `endpoints/README.md`, `prompts/SYSTEM.md` |
| env vars / launcher flags | `cas_agent/scripts/run_*.sh`, `docs/setup.md`, this file's table |
| stop / drain semantics | `scripts/kill_agent.sh` header, `docs/setup.md` §7, `README.md`, `prompts/prompt.md` "Stopping" |
| shared-dir layout | `shared/README.md`, `docs/setup.md` "What lands where", `secretary.py` SYSTEM_PROMPT |
| Slack behaviour | `docs/slack.md` |
| the MCP tool list | `tools.create_server()` **and** `tools.tool_names()` |
| what `cas init` scaffolds | `cas_cli.py`'s templates, `docs/setup.md` "Fast path", `README.md` Quick start |

`secretary.py`'s `SYSTEM_PROMPT` is an f-string that names specific shared files
and scripts. If you rename any of them, that prompt breaks silently — the
secretary will just fail to find things at runtime.

### Things not to do

- Do not add a central controller, scheduler, or database. Coordination is
  file-based and decentralised by design; agents may be run by different people
  on different machines with different allocations.
- Do not make the agent stop when it finds a good result. `prompt.md` states
  repeatedly that a good result means probe nearby. It is a search, not an
  optimiser with a termination condition.
- Do not commit secrets. `.slack_webhook` and `.slack_bot_token` are gitignored
  and belong in `$HOME`.
- Do not commit run output. `shared/logs/`, `shared/runs/`, and
  `shared/journal/figures/*` are gitignored; `shared/` in the repo is an empty
  template.
- Do not commit `workflows/`. It is gitignored — each entry under it is a
  `cas init`-scaffolded workflow (task, config with a real endpoint UUID,
  prompts, its own shared dir), specific to one user/machine/campaign.
- Do not rewrite `prompt.md`'s method sections to be terser. The verbosity is
  deliberate — it is prompt engineering for the CAS agent, and the five-step
  cycle, the "predict before you run" rule, and the append-only rules are the
  product.
- Do not replace the polling with event-driven watching (see 4.6).
- Do not remove the `is_error: True` flags on refused submissions in `tools.py`;
  the LLM relies on them to distinguish a refusal from a result.
