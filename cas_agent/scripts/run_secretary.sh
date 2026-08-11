#!/bin/bash
# OPTIONAL. Answers board questions so the agents are not interrupted.
# Run from anywhere: ./run_secretary.sh (this script cd's to cas_agent/ itself, so
# secretary.py's sibling imports resolve the same way agent.py's do).
set -euo pipefail
cd "$(dirname "$0")/.."
# source "$HOME/miniconda3/etc/profile.d/conda.sh" && conda activate cas
umask 002
export PATH="$HOME/.local/bin:$PATH"
export SHARED_DIR="$(cd ../shared && pwd)"
# export SLACK_WEBHOOK_FILE="$HOME/.slack_webhook"
export SECRETARY_POLL=10
echo "[run] secretary -> $SHARED_DIR/ANNOUNCEMENTS.md"
python -u secretary.py
