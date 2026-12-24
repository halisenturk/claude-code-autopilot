#!/usr/bin/env python3
"""Print the id of the latest real conversation in a Claude Code project folder.

Usage: latest-conversation.py ~/.claude/projects/<folder> [fresh-id]

"Latest" means the newest user or assistant message, not the newest file date: opening an old
conversation also touches its file. Two kinds of conversation are ignored:
  - copies made by nightly-handover.sh (their prompt contains MARKER);
  - automation: conversations where every entry came from `claude -p` (entrypoint "sdk-cli").
A conversation that nightly-handover.sh opened also starts with "sdk-cli" entries. It counts as real
as soon as somebody writes in it (entrypoint "cli"), or when its id is passed as [fresh-id].
"""
import glob
import json
import os
import sys

MARKER = "automatic NIGHTLY HANDOVER"


def last_real_message(path: str, fresh_id: str = "") -> str:
    """Timestamp of the last message, or "" when the conversation should be ignored."""
    last, entrypoints = "", set()
    with open(path, errors="ignore") as lines:
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("entrypoint"):
                entrypoints.add(entry["entrypoint"])
            if entry.get("type") not in ("user", "assistant"):
                continue
            content = entry.get("message", {}).get("content")
            if entry["type"] == "user" and isinstance(content, str) and MARKER in content[:60]:
                return ""
            last = max(last, entry.get("timestamp", ""))
    if entrypoints == {"sdk-cli"} and os.path.basename(path)[:-6] != fresh_id:
        return ""
    return last


def latest(folder: str, fresh_id: str = "") -> str:
    files = sorted(glob.glob(os.path.join(folder, "*.jsonl")), key=os.path.getmtime)[-40:]
    ranked = [(last_real_message(f, fresh_id), os.path.basename(f)[:-6]) for f in files]
    return max((r for r in ranked if r[0]), default=("", ""))[1]


if __name__ == "__main__":
    print(latest(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""))
