"""Example task plug-in: scaling study of a toy MPI job.

This is the file you replace to point CAS at your own science. The framework owns
everything else (claims, futures, capacity, draining, the board); this file says
what a job IS.

The contract, in full:

    JOB_DESC      str    what the agent reads about the remote job
    JOB_SCHEMA    dict   arguments the agent passes, name -> type
    job_key(args) str    stable identity for this piece of work, used to claim it
                         and to refuse duplicates
    remote_fn(args, target)     runs ON THE CLUSTER. See the warning below.
    bucket_for(args)     optional; pick a named bucket from config.json
    LOCAL_DESC / LOCAL_SCHEMA / local_fn(args)   optional local comparator

The search here: how does the toy MPI job's throughput scale with sample count,
and how does the Monte Carlo error fall? Deliberately simple -- the point is to
watch the machinery work end to end before you plug in real science.
"""

# --- the remote job -------------------------------------------------------------

JOB_DESC = (
    "Run the toy MPI pi-estimation job on the cluster and return immediately with a "
    "job_id (it does NOT wait). Pass samples (total Monte Carlo samples across all "
    "ranks, e.g. 10000000) and optionally seed (int, default 0). Collect the result "
    "later with get_completed_jobs; it returns pi_estimate, abs_error, nranks, "
    "seconds and samples_per_sec. Bigger samples means a longer run and a smaller "
    "error. One job per (samples, seed)."
)

JOB_SCHEMA = {"samples": int, "seed": int}


def job_key(args):
    """Identity of this piece of work. Two agents asking for the same key will not
    both run it, and one agent will not fire it twice."""
    return f"samples={int(args['samples'])},seed={int(args.get('seed', 0))}"


def remote_fn(args, target):
    """Runs on the compute system, launched by Globus Compute.

    IMPORTANT: this function is shipped to the worker BY SOURCE. It cannot see this
    module's imports, globals, or any other function here. Everything it needs must
    be imported inside the body or passed in through `args` / `target`. That is why
    the imports are where they are -- it is not a style choice.

    `target` comes from the chosen system's "target" block in config.json, plus
    ppn and nranks resolved from the bucket.
    """
    import json
    import os
    import subprocess
    import time

    work_dir = target.get("work_dir", ".")
    script = os.path.join(work_dir, "mpi_pi.py")
    nranks = int(target.get("nranks", 1))
    ppn = int(target.get("ppn", 1))

    samples = int(args["samples"])
    seed = int(args.get("seed", 0))
    tag = f"samples{samples}_seed{seed}"
    os.makedirs(work_dir, exist_ok=True)
    log_path = os.path.join(work_dir, f"{tag}.log")

    launcher = target.get("launcher", "mpiexec")
    cmd = [launcher, "-n", str(nranks)]
    if target.get("ppn_flag", "-ppn"):
        cmd += [target.get("ppn_flag", "-ppn"), str(ppn)]
    cmd += ["python", script, f"--samples={samples}", f"--seed={seed}"]

    started = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=int(target.get("timeout", 3600)))
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}", "cmd": " ".join(cmd)}

    try:
        with open(log_path, "w") as f:
            f.write("$ " + " ".join(cmd) + "\n\n" + proc.stdout + "\n" + proc.stderr)
    except Exception:
        pass

    if proc.returncode != 0:
        return {"error": (proc.stderr or proc.stdout)[-2000:], "cmd": " ".join(cmd),
                "log": log_path}

    # The job prints one JSON line; take the last one so any MPI banner is ignored.
    payload = None
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except Exception:
            continue
    if payload is None:
        return {"error": "no JSON line in output", "stdout_tail": proc.stdout[-500:],
                "log": log_path}

    payload.update(samples=samples, seed=seed, wall_seconds=round(time.time() - started, 1),
                   log=log_path)
    return payload


def bucket_for(args):
    """Optional. Route big runs to a bigger bucket, if the site defines one.
    Returning a name that does not exist in config.json is an error, so keep it
    aligned with the buckets you actually configured."""
    return "default"


# --- the local comparator (optional) ---------------------------------------------
# Delete this section if your task has no cheap local baseline. The framework only
# offers submit_local / get_local_completed when local_fn exists.

LOCAL_DESC = (
    "Run the same pi estimation locally on this host, single process, as a cheap "
    "baseline to compare against the cluster run. Pass samples (keep it small, e.g. "
    "1000000 -- this is not parallel). Returns pi_estimate, abs_error and seconds. "
    "Use it to sanity-check a cluster result or to estimate error before spending "
    "cluster time."
)

LOCAL_SCHEMA = {"samples": int, "seed": int}


def local_fn(args):
    """Runs on the agent's own host, in a worker thread. Unlike remote_fn this is a
    normal function -- it can use this module's imports."""
    import os
    import subprocess
    import sys

    here = os.path.dirname(os.path.abspath(__file__))
    samples = int(args["samples"])
    seed = int(args.get("seed", 0))
    cmd = [sys.executable, os.path.join(here, "mpi_pi.py"),
           f"--samples={samples}", f"--seed={seed}"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}
    if proc.returncode != 0:
        return {"error": (proc.stderr or proc.stdout)[-1000:]}
    import json
    for line in reversed(proc.stdout.strip().splitlines()):
        try:
            out = json.loads(line)
            out["where"] = "local"
            return out
        except Exception:
            continue
    return {"error": "no JSON line in output", "stdout_tail": proc.stdout[-500:]}
