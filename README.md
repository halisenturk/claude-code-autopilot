# claude-code-autopilot — always-on Claude Code sessions on a home server

I run **six Claude Code sessions 24/7** on my home server, one per project (homelab, social media pipeline, website,
job search, portfolio, general). I talk to them from my phone or laptop through **Remote Control**. This repo has the
small pieces that make that reliable:

| Piece | What it does |
|---|---|
| [`systemd/claude-rc-homelab.service`](systemd/claude-rc-homelab.service) | One systemd **user** service per project: starts at boot, restarts on crash, gives Claude a pseudo-terminal with `script`. |
| [`bin/rc-launch.sh`](bin/rc-launch.sh) | Opens the **latest real conversation** of the folder instead of a fixed `--resume <id>`. After a reboot or `/clear`, you land where you left off. Automation conversations are skipped (rule in [`bin/latest-conversation.py`](bin/latest-conversation.py), with [tests](tests)). |
| [`bin/nightly-handover.sh`](bin/nightly-handover.sh) + [`nightly-handover@.timer`](systemd/nightly-handover@.timer) | Every evening at 21:30, for the sessions that need it (three of my six): in a **fork** of the day's conversation Claude writes the handover notes (+ commit/push). Only if that succeeds, a fresh empty conversation is opened and the service switches to it. |
| `OnFailure=notify-failure@%n.service` | If the handover fails, a Telegram message arrives (see the [homelab](https://github.com/halisenturk/homelab) repo, `scripts/alerting`). |

> **Built with Claude Code**, for Claude Code.

## Why

- **Small context every morning, no lost knowledge.** Long conversations get slow and expensive. The handover moves what
  matters into versioned notes (`CLAUDE.md`, the project's "where we left off" file) and starts clean.
- **Safe by construction.** The handover runs on `--fork-session`: the original conversation is never touched. The
  service only switches after the notes were written and the model answered the `HANDOVER-DONE` marker.
- **Quota-friendly.** Conversations not used that day are skipped. If someone is typing (file changed in the last
  3 minutes), it waits up to an hour.
- **It never takes a conversation away from somebody.** Still in use after that hour: nothing happens until the next evening. Used again while
  the notes are being written: the notes are kept, and the session stays open.
- **Recoverable.** One-time override: put an id in `~/.local/state/rc-launch/<name>.force`. Every choice is logged.

## How it works

```mermaid
sequenceDiagram
  participant T as systemd timer 21:30
  participant H as nightly-handover.sh
  participant C as Claude (fork of today's conversation)
  participant S as claude-rc-<project>.service
  T->>H: start (oneshot)
  H->>H: find latest real conversation, skip if unused today
  H->>C: claude -p --resume <id> --fork-session -- "<handover prompt>"
  C-->>H: notes updated, committed … HANDOVER-DONE
  H->>H: used again in the meantime? then stop here
  H->>H: claude -p --session-id <new> "ready"
  H->>S: write <new> to .force, restart service
  S->>S: rc-launch.sh → claude --resume <new> --remote-control <project>
  Note over H: any failure → exit 1 → OnFailure → Telegram
```

## Setup

```bash
git clone https://github.com/halisenturk/claude-code-autopilot ~/claude-code-autopilot
cp ~/claude-code-autopilot/systemd/* ~/.config/systemd/user/
# edit WorkingDirectory / --remote-control name in claude-rc-homelab.service (copy it once per project)
systemctl --user daemon-reload
systemctl --user enable --now claude-rc-homelab.service
systemctl --user enable --now nightly-handover@claude-rc-homelab.timer
loginctl enable-linger "$USER"   # user services keep running without a login
```

Dry run (shows which conversation would be handed over, changes nothing):
`bin/nightly-handover.sh claude-rc-homelab --dry-run`

## Three bugs worth sharing

**The silent failure.** For two weeks the handover failed every night and nobody noticed. `--add-dir` accepts **several** folders, so it
swallowed the prompt as if it were one more folder. The fix is one `--` ("end of options") before the prompt. The
lesson was bigger than the bug: every scheduled job now has `OnFailure=` so failures reach my phone.

**The filter that was too wide.** After a reboot, a session reopened an old conversation instead of today's. The rule
"skip conversations started by automation" looked for *any* automation entry, and the conversation the handover opens
every evening starts with exactly such an entry. So the one I had used all day was skipped. Now a conversation is
skipped only if *every* entry comes from automation, and that case has its own test.

**The good moment that never came.** The script waited an hour for a quiet moment, and then went ahead *anyway*: the loop ended, and nothing
after it asked why. It could have closed a session in the middle of a sentence. A review found it before it happened. A wait needs two exits,
"now it is quiet" and "it never got quiet", and the second one must be written down too.

## Tests

`python3 -m unittest discover -s tests` runs both scripts against a fake home folder, with a fake `claude`, `systemctl` and `pkill`: which
conversation is chosen, what happens when the notes fail, when somebody is still working, and when somebody comes back too early.

## Requirements
Linux with systemd, Claude Code CLI (`~/.local/bin/claude`), `uuidgen`, Python 3 only for choosing the conversation.

These scripts are the English, generalised version of the ones I run on Ubuntu 26.04. Try the handover with `--dry-run` first.

## En français

Six assistants Claude Code ouverts en permanence sur mon serveur, un par projet, accessibles depuis le téléphone. Chaque soir, pour ceux qui en ont
besoin, un script fait écrire les notes de passation dans une copie de la conversation, puis ouvre une page blanche pour le lendemain. En cas
d'échec, rien n'est fermé et je reçois un message. Et si quelqu'un travaille encore, le script attend, puis laisse la conversation tranquille.

## License
MIT
