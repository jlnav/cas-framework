#!/bin/bash
# OPTIONAL. Sync the shared directory between machines with Globus Transfer (no ssh).
#
# Only needed if the agent host and the compute system do not see the same
# filesystem, or if you want to publish results to collaborators. If everything is
# on one filesystem, you do not need this script.
#
# FILL IN the collection IDs and paths below -- the values here are placeholders.
# One-time setup (Globus Connect Personal + `globus login`) is in
# docs/globus_transfer.md.
#
#   1) pull : bring outputs produced on the compute system back into the shared dir
#   2) push : publish the shared dir to a mirror collaborators can read
set -euo pipefail

# --- collection IDs (from your Globus setup) ---
LOCAL_EP="00000000-0000-0000-0000-000000000000"    # the agent host (Globus Connect Personal)
COMPUTE_EP="00000000-0000-0000-0000-000000000000"  # the HPC filesystem collection
MIRROR_EP="$COMPUTE_EP"                            # where collaborators read from

# --- paths (Globus paths are relative to the collection ROOT, not POSIX paths) ---
COMPUTE_OUTPUT="/myproject/runs/outputs/"          # what the remote jobs write
LOCAL_SHARED="/path/to/shared/"                    # this workflow's SHARED_DIR
LOCAL_OUTPUT="${LOCAL_SHARED}outputs/"
MIRROR="/myproject/mirror/shared/"

# The pull is only needed if jobs leave artefacts on the compute filesystem that the
# agent has to read back. Skip it with --no-pull (or PULL_OUTPUTS=0).
PULL_OUTPUTS="${PULL_OUTPUTS:-1}"
[ "${1:-}" = "--no-pull" ] && PULL_OUTPUTS=0

# 1) compute -> local. Must finish BEFORE the push, so the mirror reflects the latest.
if [ "$PULL_OUTPUTS" = "1" ]; then
  T1=$(globus transfer "$COMPUTE_EP:$COMPUTE_OUTPUT" "$LOCAL_EP:$LOCAL_OUTPUT" \
    --recursive --sync-level mtime \
    --label "compute->local outputs" --format unix --jmespath 'task_id')
  echo "pull submitted: $T1  (waiting...)"
  globus task wait "$T1"
else
  echo "skipping pull (--no-pull / PULL_OUTPUTS=0)"
fi

# 2) local -> mirror: publish the now-current shared dir. Recursive, so anything a
# run writes under it (including runs/<run_id>/) is mirrored automatically.
T2=$(globus transfer "$LOCAL_EP:$LOCAL_SHARED" "$MIRROR_EP:$MIRROR" \
  --recursive --sync-level mtime --label "local->mirror shared" \
  --format unix --jmespath 'task_id')
echo "mirror push submitted: $T2  (waiting...)"
globus task wait "$T2"

echo "All transfers complete."
