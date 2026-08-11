#!/bin/bash
# Launch the agent. Copy this per site/role and edit.
# Run from anywhere: ./run_example.sh (this script cd's to cas_agent/ itself, since
# agent.py does a sibling `import tools` and must run with cas_agent/ as its cwd).
# Run it inside tmux or screen -- a dropped connection kills a foreground agent.
set -euo pipefail
cd "$(dirname "$0")/.."

# Activate whatever environment has claude-agent-sdk + globus-compute-sdk installed.
# source "$HOME/miniconda3/etc/profile.d/conda.sh" && conda activate cas

umask 002                                     # keep shared files group-writable
export PATH="$HOME/.local/bin:$PATH"          # claude CLI

export SYSTEM=example                         # which entry in config.json
export ROLE=explore                           # free-form; the prompt defines roles
export TASK_DIR="$(cd ../example && pwd)"   # folder holding your task.py
export TASK_MODULE=task                       # module name inside TASK_DIR
export SHARED_DIR="$(cd ../shared && pwd)"

export CAS_MAX_SUBMITS=50                     # backstop on total remote jobs
# export CAS_MAX_RUNTIME=216000               # wallclock cap (s); drains before exiting
# export USER_PROMPT_FILE=user_prompt.md      # swap in a different task brief (bare
#                                              # filename, resolved inside prompts/)

# Slack is optional; without a webhook file the agent just runs quietly.
# export SLACK_WEBHOOK_FILE="$HOME/.slack_webhook"
export NOTIFY_START=false
export NOTIFY_DAILY=true
export NOTIFY_FINISH=true

echo "[run] SYSTEM=$SYSTEM ROLE=$ROLE TASK=$TASK_MODULE SHARED_DIR=$SHARED_DIR"
python -u agent.py
