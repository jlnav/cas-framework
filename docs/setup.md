# Setup

Getting from a clone to a running agent. Slack and Globus Transfer are optional
and are covered separately; you do not need either to run.

## Fast path: `cas init`

Once you have a Globus Compute endpoint (step 2 below), `cas init` does steps
3-5 for you: it checks the requirements from step 1, asks for the endpoint
UUID, asks for a name, and scaffolds a self-contained workflow under
`workflows/<name>/` — a copy of the example task, a `config.json` with the UUID
filled in, its own prompt files, and a `run.sh` — then prints exactly what to
edit before running it.

```
pip install -e .
cas init
```

The rest of this page is the manual walkthrough `cas init` automates, useful if
you want to understand what each piece does or you are not starting from the
bundled example.

## 1. Install

Python 3.10+ and:

```
pip install -r requirements.txt
```

You also need the `claude` CLI on your PATH and authenticated. Check with
`claude --version`.

## 2. Get a Globus Compute endpoint

The agent submits work through Globus Compute, so you need an endpoint running on
the machine that will do the compute.

```
pip install globus-compute-endpoint
globus-compute-endpoint configure my-endpoint
globus-compute-endpoint start my-endpoint
globus-compute-endpoint list          # note the endpoint UUID
```

On an HPC system the endpoint's template controls how jobs reach the batch
scheduler (account, queue, node counts, walltime). The framework supplies those
per job from `config.json`, so the template must accept them as variables rather
than hard-code one shape.

`endpoints/` has working templates for PBS (tested on ALCF Polaris) and Slurm.
Copy the closer one and edit the marked lines:
**[../endpoints/README.md](../endpoints/README.md)**.

Verify the endpoint works on its own before involving the agent — a broken
endpoint looks exactly like an agent that submits and never gets anything back.
There is a two-line test for this in the endpoints README.

## 3. Configure your system

`cas init` generates this file per workflow, under `workflows/<name>/config.json`
(referenced by `CONFIG_FILE` in the generated `run.sh`), with the endpoint UUID
already filled in. To edit it by hand instead, or to edit the bundled example's
own `cas_agent/config.json`: set the endpoint UUID, and under `target` put any
paths the remote job needs. Buckets are named resource shapes; one is enough to
start.

```json
"example": {
  "endpoint": "your-endpoint-uuid",
  "ppn": 4,
  "max_concurrent": 2,
  "target": {"work_dir": "/path/on/the/compute/system/cas_runs"},
  "buckets": {
    "default": {
      "num_nodes": 1,
      "user_config": {"account": "MYPROJECT", "queue": "debug",
                      "num_nodes": 1, "walltime": "00:30:00"}
    }
  }
}
```

`max_concurrent` caps how many jobs are queued or running at once. Keep it small
at first.

## 4. Write your task

One file saying what a job is: see **[writing_a_task.md](writing_a_task.md)**.
`cas init` starts you off with a copy of `example/task.py` in your new
workflow directory; start by editing that (or copy `example/` yourself if
working by hand).

To run the bundled example instead, copy `mpi_pi.py` (also copied into your
workflow directory by `cas init`) to the `work_dir` you set above on the
compute system.

## 5. Describe the domain

Two files the agent reads, per workflow:

- `prompts/prompt.md` — how to work (cycles, logbook, journal). Generic; the
  only part to edit is the **DOMAIN** section at the end, describing what is being
  searched and what makes a result good.
- `prompts/user_prompt.md` — the brief for one particular run. Swap it per run
  with `USER_PROMPT_FILE=my_prompt.md` (resolved inside `PROMPTS_DIR`).

A workflow scaffolded by `cas init` has its own copy of both, under
`workflows/<name>/prompts/`, referenced by `PROMPTS_DIR` in its `run.sh`. Editing
the bundled example directly instead means editing `cas_agent/prompts/`.

The agent's search is only as good as its understanding of what it is looking for.

## 6. Run

`cas init` generates `workflows/<name>/run.sh` already pointed at that
workflow's task, config, prompts and shared dir. Edit it further if needed,
then:

```
bash workflows/<name>/run.sh
```

To run the bundled example directly instead, edit
`cas_agent/scripts/run_example.sh` (environment, `SHARED_DIR`, `TASK_DIR`), then:

```
cd cas_agent/scripts
./run_example.sh
```

Run it in `tmux` or `screen`. A dropped connection sends SIGHUP and kills a
foreground agent.

Watch it work:

```
./list_agents.sh                    # agents running now
tail -f ../../shared/logs/run_*.log
```

## 7. Stop it

```
./kill_agent.sh --drain <run_id>    # finish current work, write up, exit
./kill_agent.sh --now   <run_id>    # SIGTERM (abandons in-flight jobs)
```

`--drain` is the normal way: the agent stops submitting, collects what is already
running, writes up the cycle, then exits. It sends no signal, so it works from any
machine that can see the shared directory. `--now` refuses to run if the agent is
on a different host, since a signal cannot cross hosts and the PID would likely
belong to something unrelated.

## What lands where

Everything shared lives in `SHARED_DIR`:

```
results.jsonl      one JSON object per result
LOGBOOK.md         terse cross-run memory
JOURNAL.md         written-up cycles
claims.jsonl       cross-agent work claims (do not edit)
jobs.jsonl         every job submitted and collected (audit trail)
runs/<run_id>/     metadata, prompt snapshots, heartbeat
run/               secretary and Slack-bridge state
logs/              per-run stdout
```

Each run snapshots the prompts it used into its run directory, so a result stays
reproducible after you change the prompts.

`jobs.jsonl` is written by the framework and read by nobody: a line per `submit`
and `completed` (plus the local equivalents), so you can reconstruct what a run
fired without replaying its log. Note `run/` and `runs/` are different
directories — `runs/` is per-run history, `run/` is helper-process state.

## Running several agents

Point more than one agent at the same `SHARED_DIR`, with different `SYSTEM` or
`ROLE` values. They coordinate through `claims.jsonl`: an agent claims a piece of
work before running it, so no two duplicate each other. They can be on different
machines as long as all of them can see the directory.

`ROLE` is free text — it means whatever your `prompt.md` says it means.

## Optional extras

- **[slack.md](slack.md)** — status messages, and two-way chat with a running
  agent.
- **[globus_transfer.md](globus_transfer.md)** — sync the shared directory
  between machines, or publish it to collaborators.

## Troubleshooting

**Submits succeed but nothing ever comes back.** Usually the endpoint. Check
`globus-compute-endpoint list` on the compute machine, and its logs. The agent
has a `check_backend` tool and will normally notice by itself.

**`NameError` inside the remote function.** It was shipped by source without the
rest of your module — see the self-contained rule in
[writing_a_task.md](writing_a_task.md).

**An agent shows as running after it died.** It should not: liveness is a recent
heartbeat, not a marker file, so a crash goes stale on its own within ~5 minutes.
If `list_agents.sh` still shows it, check the clock on the machine that wrote it.

**Work is claimed but nothing is running.** An orphaned claim from a crashed
session. The agent can free it with `release_claim`; claims also expire on their
own after `CLAIM_STALE_SECONDS` (default 6h).
