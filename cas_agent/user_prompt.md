# This run: scaling and accuracy of the example MPI job

Run type: **exploratory**. Goal for this run: characterise how the toy MPI pi job
behaves as the sample count changes — both how fast the Monte Carlo error falls
and where throughput stops improving.

## Objective

- Establish the **error exponent**: fit `abs_error` against `samples` and report
  the exponent with the runs that support it. The theoretical value is -0.5;
  say whether the data agrees, and within what scatter.
- Find the **throughput knee**: the sample count below which `samples_per_sec` is
  dominated by startup rather than useful work.
- Report both with the specific runs behind them, not impressions.

## How to start

Follow the standard run-start and cycle method (summarize the LOGBOOK, then
hypothesize — see prompt.md). Frame your opening hypothesis around one of the two
objectives above.

## Priorities

1. Use `submit_local` first to get cheap points and a feel for the scale — it
   costs no allocation.
2. Then use `submit_job` to span sample counts over several orders of magnitude.
   Vary `seed` at a fixed `samples` to separate run-to-run scatter from a real
   trend; a single run per point cannot distinguish them.
3. Stop extending a sweep once the trend is established, and say what it rules
   out.

Log each result to `results.jsonl` as it lands, and write up each cycle in
`JOURNAL.md` with a figure.
