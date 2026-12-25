#!/usr/bin/env bash
# nightly-handover.sh: every evening, for one Claude Code Remote Control session:
#   1) in a FORK of the current conversation (--fork-session), update the project's handover notes (+ commit/push),
#   2) only if that worked, open a fresh empty conversation (like /clear) and restart the service on it.
# Result: every morning starts with a small context, and nothing from yesterday is lost (it's in the notes).
# Usage:  nightly-handover.sh <service-name> [--dry-run]      e.g. nightly-handover.sh claude-rc-homelab
# Timer:  systemctl --user enable --now nightly-handover@claude-rc-homelab.timer
# The old conversation is never deleted; the service just moves to the new one.
# If somebody is still working after an hour, or comes back while the notes are being written, the session is left alone.
set -uo pipefail
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
SVC="${1:?service name required}"
UNIT="$HOME/.config/systemd/user/$SVC.service"
CLAUDE="$HOME/.local/bin/claude"
LOG_DIR="$HOME/.local/state/nightly-handover"; mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/$SVC.log"
log(){ echo "$(date '+%F %T') $*" >> "$LOG"; }

[ -f "$UNIT" ] || { log "ERROR: $UNIT missing"; exit 1; }
EXEC=$(grep '^ExecStart=' "$UNIT")
DIR=$(grep '^WorkingDirectory=' "$UNIT" | cut -d= -f2- | sed "s#%h#$HOME#")
NAME=$(grep -oP -- '--remote-control \K\S+' <<<"$EXEC")
OLD=$(cat "$HOME/.local/state/rc-launch/$NAME.id" 2>/dev/null || true)
# /clear starts a new conversation but the .id file keeps the old one until the service restarts →
# find the real latest conversation with the same rule as rc-launch.sh.
LATEST=$(python3 -I "$HERE/latest-conversation.py" "$HOME/.claude/projects/$(sed 's#[^a-zA-Z0-9]#-#g' <<<"$DIR")" "$OLD")
[ -n "$LATEST" ] && OLD="$LATEST"
MODEL=$(grep -oP -- '--model \S+' <<<"$EXEC" || true)
[ -n "$OLD" ] && [ -n "$DIR" ] && [ -n "$NAME" ] || { log "ERROR: could not read id/dir/name"; exit 1; }
[ "${2:-}" = "--dry-run" ] && { echo "$SVC → conversation=$OLD dir=$DIR"; exit 0; }
log "start: $SVC dir=$DIR old=$OLD"

# Save quota: skip a conversation that wasn't used today / since the last handover.
TR=$(ls "$HOME"/.claude/projects/*/"$OLD".jsonl 2>/dev/null | head -1)
[ -n "$TR" ] || { log "skipped: no conversation file"; exit 0; }
MT=$(stat -c %Y "$TR")
if [ -f "$LOG_DIR/$SVC.last" ] && [ "$(cat "$LOG_DIR/$SVC.last")" = "$OLD $MT" ]; then log "skipped: unused since last handover"; exit 0; fi
if [ $(( $(date +%s) - MT )) -gt 86400 ]; then log "skipped: unused for 24 h"; exit 0; fi

# If the conversation changed in the last 3 min (someone is working), wait 5 min at a time, up to 60 min.
for i in $(seq 1 12); do
  [ $(( $(date +%s) - $(stat -c %Y "$TR") )) -lt 180 ] || break
  [ "$i" = 12 ] && { log "skipped: in use for an hour, not interrupted (notes tomorrow evening)"; exit 0; }
  log "conversation active, waiting 5 min ($i/12)"; sleep "${WAIT_SECONDS:-300}"
done
MT=$(stat -c %Y "$TR")

cd "$DIR" || exit 1
PROMPT="21:30, automatic NIGHTLY HANDOVER. Write down everything done in this conversation today, following this project's own handover rules: the Status section of CLAUDE.md and the project's 'where we left off' document. If scheduled tasks were created in this conversation (CronCreate / loop) and not deleted, list each one with its exact cron expression and prompt under '## Scheduled tasks' in CLAUDE.md, so the next session can recreate them, and note which permissions each needs (do NOT change permission settings yourself). If work is unfinished, write exactly where it stopped and the suggested next step. Make no other change to the system and run no other commands; only update the notes. If this is a Git repository, commit and push. Never write secret values. When done, write only HANDOVER-DONE on the last line."
# The "--" is REQUIRED: --add-dir accepts several folders and would otherwise swallow the prompt as one.
# (Without it this job failed every night for two weeks. That bug is why every timer here has OnFailure.)
OUT=$(timeout 30m "$CLAUDE" -p --resume "$OLD" --fork-session $MODEL \
      --permission-mode auto --add-dir "$HOME/notes" -- "$PROMPT" 2>&1)
RC=$?
printf '%s\n' "$OUT" | tail -20 >> "$LOG"
if [ $RC -ne 0 ] || ! grep -q 'HANDOVER-DONE' <<<"$OUT"; then
  log "ERROR: handover failed (rc=$RC); conversation NOT cleared"; exit 1
fi

# Writing the notes takes a few minutes. Did somebody use the conversation meanwhile? Then don't pull it away.
if [ "$(stat -c %Y "$TR")" != "$MT" ]; then log "notes written; conversation in use again, no new session opened"; exit 0; fi

NEW=$(uuidgen)
timeout 10m "$CLAUDE" -p --session-id "$NEW" $MODEL --permission-mode auto \
  "New day session (opened after the nightly handover). The user will ask 'where were we?'. For now just answer 'ready'." >> "$LOG" 2>&1 \
  || { log "ERROR: could not open a new session; service unchanged"; exit 1; }

NTR=$(ls "$HOME"/.claude/projects/*/"$NEW".jsonl 2>/dev/null | head -1)
[ -n "$NTR" ] && echo "$NEW $(stat -c %Y "$NTR")" > "$LOG_DIR/$SVC.last"
echo "$NEW" > "$HOME/.local/state/rc-launch/$NAME.force"   # rc-launch.sh would pick it anyway; make sure
systemctl --user stop "$SVC" 2>/dev/null
pkill -f -- "claude .*--remote-control $NAME( |$)" 2>/dev/null; sleep 2   # a manually started session with the same name would clash
systemctl --user start "$SVC"
log "done: $SVC → new=$NEW (service restarted)"
