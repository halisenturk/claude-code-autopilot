#!/usr/bin/env bash
# rc-launch.sh: start a Claude Code Remote Control session on the LATEST conversation of its working folder.
# Why: a fixed `--resume <id>` in the unit file goes stale. /clear starts a new conversation, but after a reboot
#      the service would reopen the old one.
# Picks: the conversation with the newest message, ignoring handover copies and automation (see latest-conversation.py).
# One-time override: write an id into ~/.local/state/rc-launch/<name>.force (deleted after use).
# The chosen id is written to ~/.local/state/rc-launch/<name>.id (nightly-handover.sh reads it).
# Usage (in ExecStart): rc-launch.sh --remote-control <name> [other claude arguments]
set -uo pipefail
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
NAME=$(grep -oP -- '--remote-control \K\S+' <<<"$*")
ST="$HOME/.local/state/rc-launch"; mkdir -p "$ST"
PROJ="$HOME/.claude/projects/$(pwd | sed 's#[^a-zA-Z0-9]#-#g')"
if [ -s "$ST/$NAME.force" ]; then ID=$(tr -dc '0-9a-f-' < "$ST/$NAME.force"); rm -f "$ST/$NAME.force"
else ID=$(python3 -I "$HERE/latest-conversation.py" "$PROJ" "$(cat "$ST/$NAME.id" 2>/dev/null)"); fi
[ -f "$PROJ/$ID.jsonl" ] || ID=""
echo "$(date '+%F %T') $NAME → ${ID:-NEW}" >> "$ST/$NAME.log"
if [ -n "$ID" ]; then echo "$ID" > "$ST/$NAME.id"; exec "$HOME/.local/bin/claude" --resume "$ID" "$@"
else exec "$HOME/.local/bin/claude" "$@"; fi
