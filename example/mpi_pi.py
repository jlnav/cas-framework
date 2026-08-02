#!/usr/bin/env python3
"""Toy MPI job: estimate pi by Monte Carlo, split across ranks.

Stands in for whatever real code you run on the cluster. It takes a sample count,
does real parallel work, and prints one JSON line so the caller can parse a result.
Runs with or without mpi4py -- without it, it is just a serial run.

    mpiexec -n 8 python mpi_pi.py --samples=10000000 --seed=1
"""

import argparse
import json
import random
import sys
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=1_000_000,
                    help="total samples across all ranks")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    try:
        from mpi4py import MPI
        comm = MPI.COMM_WORLD
        rank, nranks = comm.Get_rank(), comm.Get_size()
    except Exception:
        comm, rank, nranks = None, 0, 1

    per_rank = max(1, args.samples // nranks)
    rng = random.Random(args.seed * 100003 + rank)

    t0 = time.time()
    hits = 0
    for _ in range(per_rank):
        x, y = rng.random(), rng.random()
        if x * x + y * y <= 1.0:
            hits += 1
    elapsed = time.time() - t0

    if comm is not None:
        hits = comm.reduce(hits, op=MPI.SUM, root=0)
        total = comm.reduce(per_rank, op=MPI.SUM, root=0)
        slowest = comm.reduce(elapsed, op=MPI.MAX, root=0)
    else:
        total, slowest = per_rank, elapsed

    if rank == 0:
        estimate = 4.0 * hits / total
        # One JSON line on stdout is the contract with task.py.
        print(json.dumps({
            "pi_estimate": estimate,
            "abs_error": abs(estimate - 3.141592653589793),
            "samples": total,
            "nranks": nranks,
            "seconds": round(slowest, 3),
            "samples_per_sec": int(total / slowest) if slowest > 0 else None,
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
