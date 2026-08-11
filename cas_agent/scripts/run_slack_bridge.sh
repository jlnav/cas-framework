#!/bin/bash
# OPTIONAL. Forwards Slack messages that @-mention the bot onto the announcements
# board. Needs a bot token with channels:history -- see docs/slack.md.
# Run from anywhere: ./run_slack_bridge.sh (this script cd's to cas_agent/ itself).
set -euo pipefail
cd "$(dirname "$0")/.."
# source "$HOME/miniconda3/etc/profile.d/conda.sh" && conda activate cas
umask 002
export SHARED_DIR="$(cd ../shared && pwd)"
export SLACK_CHANNEL=C0000000000                  # channel ID to read
export SLACK_BOT_TOKEN_FILE="$HOME/.slack_bot_token"
export SLACK_BOT_NAME="@cas_agent"                # plain-text mention fallback
export SLACK_FETCH_POLL=30
echo "[run] slack bridge -> $SHARED_DIR/ANNOUNCEMENTS.md"
python -u slack_to_board.py
