# Writing a task

A task is one Python file. It says what a job **is**; the framework owns
everything around it — claiming work so two agents never duplicate it, tracking
jobs, capacity limits, draining on shutdown, the announcements board, and chat
notification.

Start by copying `example/` and editing it.

## The contract

```python
JOB_DESC   = "..."          # what the agent reads about this job
JOB_SCHEMA = {"size": int}  # arguments the agent passes: name -> type
def job_key(args) -> str    # stable identity, used to claim work and refuse duplicates
def remote_fn(args, target) # runs ON THE COMPUTE SYSTEM
```

Optional:

```python
def bucket_for(args) -> str                  # route to a named bucket in config.json
LOCAL_DESC, LOCAL_SCHEMA, local_fn(args)     # a cheap comparator on the agent's host
def preflight() -> list[str]                 # your own startup checks
```

If `local_fn` is absent, the framework simply does not offer the local tools to
the agent. Nothing else changes.

## preflight

Optional. The agent runs its own checks before the first round — the task
contract, `SHARED_DIR`, `SYSTEM.md`, the endpoint — and exits if any fail. If
your task defines `preflight()`, it is called as part of that and its return
value is merged into the same list.

Return a list of problem strings, or an empty list (or `None`) if all is well.
Any problem stops the run before it starts, with your message printed alongside
the framework's.

```python
def preflight():
    problems = []
    if not os.path.isfile(SOLVER_INPUT_DECK):
        problems.append(f"input deck missing: {SOLVER_INPUT_DECK}")
    return problems
```

Use it for what the framework cannot know: that your binary is where `target`
says it is, that an input deck parses, that a licence is reachable. It runs on
the **agent host**, not the compute system, so it cannot check remote paths
unless that filesystem is shared. Raising instead of returning is caught and
reported as a problem, but a returned message is clearer.

## JOB_DESC is a prompt

This is the main thing the agent reads to decide how to use your job, so it
deserves real care. Say what the job does, what each argument means and its
rough range, what comes back, and roughly what it costs. Vague descriptions
produce vague searching.

Compare:

> "Runs the simulation."

with:

> "Run the toy MPI pi-estimation job on the cluster and return immediately with a
> job_id (it does NOT wait). Pass samples (total Monte Carlo samples across all
> ranks, e.g. 10000000) and optionally seed (int, default 0). Collect the result
> later with get_completed_jobs; it returns pi_estimate, abs_error, nranks,
> seconds and samples_per_sec. Bigger samples means a longer run and a smaller
> error."

## remote_fn must be self-contained

Globus Compute ships your function
to the worker **by source**. It does not ship the rest of the module. On the
worker there are no module-level imports, no globals, no other functions from
your file — only the source of `remote_fn` itself.

So:

- put every `import` **inside** the function body
- do not call other functions defined in your task file
- do not read module-level constants
- pass everything else in through `args` and `target`

```python
def remote_fn(args, target):
    import json, os, subprocess     # inside, not at the top of the file
    work_dir = target["work_dir"]   # from config.json, not a global
    ...
```

A function that works when you import it locally can still fail on the worker for
exactly this reason, and the error is usually a confusing `NameError`.

## args and target

`args` is what the agent passed, matching `JOB_SCHEMA`.

`target` is the `target` block of the selected system in `config.json`, plus
`ppn` and `nranks` resolved from the chosen bucket. Put any path the remote side
needs into that block — it is the only way the worker learns about your
filesystem layout.

## job_key

Return a short stable string identifying the piece of work — the same inputs must
always give the same key. It is used for two things: claiming work in
`claims.jsonl` so a second agent skips it, and refusing a duplicate submission
from an agent that has forgotten what it already fired.

```python
def job_key(args):
    return f"samples={int(args['samples'])},seed={int(args.get('seed', 0))}"
```

Do not include anything incidental (a timestamp, a run id) — that would make
every submission look like new work and defeat both purposes.

## Getting your code onto the compute system

The framework ships `remote_fn`'s source, not your data files or helper scripts.
Anything `remote_fn` invokes — a binary, a script, an input deck — must already
exist on the compute system, at a path you record in the system's `target` block.
`cas_agent/scripts/sync_shared.sh` can help move files if the two machines do not
share a filesystem.

## Returning results

Return a JSON-serialisable dict. Include enough to identify the run, since it
lands in `results.jsonl` and a later agent has only what you wrote:

```python
return {"pi_estimate": 3.14159, "abs_error": 1.2e-5, "samples": 10_000_000,
        "seconds": 42.1, "log": log_path}
```

On failure, return `{"error": "..."}` rather than raising — the agent sees it,
can log it, and can decide whether to retry. Include enough context to act on
(the last part of stderr, the command that ran, the log path). An exception is
caught and reported too, but a deliberate error message is far more useful.

## Checklist

- [ ] `JOB_DESC` explains arguments, return values and cost
- [ ] every import inside `remote_fn`
- [ ] `remote_fn` calls nothing else from your file
- [ ] paths come from `target`, not module constants
- [ ] `job_key` is stable and carries nothing incidental
- [ ] failures return `{"error": ...}` with useful context
- [ ] whatever `remote_fn` invokes exists on the compute system
- [ ] anything else the task assumes is checked in `preflight()`
