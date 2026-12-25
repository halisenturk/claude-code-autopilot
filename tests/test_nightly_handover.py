"""python3 -m unittest discover -s tests   (fake home folder, fake `claude`, `systemctl` and `pkill`: nothing real is touched)"""
import json
import os
import pathlib
import subprocess
import tempfile
import time
import unittest

BIN = pathlib.Path(__file__).resolve().parent.parent / "bin"
SESSION = "11111111-1111-4111-8111-111111111111"

# First call (--fork-session) = writes the notes. Second call (--session-id) = opens the new conversation.
FAKE_CLAUDE = """#!/bin/bash
echo "$*" >> "$HOME/claude-calls"
case "$*" in
  *--fork-session*) [ -z "$TOUCH_DURING_NOTES" ] || { sleep 1.1; touch "$CONVERSATION"; }; echo "${ANSWER:-HANDOVER-DONE}" ;;
  *--session-id*) while [ "$1" != --session-id ]; do shift; done; echo '{}' > "$(dirname "$CONVERSATION")/$2.jsonl" ;;
esac
"""


class NightlyHandover(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = pathlib.Path(temporary.name)
        work = self.home / "demo"
        units = self.home / ".config/systemd/user"
        tools = self.home / "tools"
        for folder in (work, units, tools, self.home / ".local/bin", self.home / ".local/state/rc-launch"):
            folder.mkdir(parents=True)
        (units / "claude-rc-demo.service").write_text(
            "[Service]\nWorkingDirectory=%h/demo\nExecStart=/x/rc-launch.sh --remote-control demo-test\n")
        project = self.home / ".claude/projects" / "".join(c if c.isalnum() and c.isascii() else "-" for c in str(work))
        project.mkdir(parents=True)
        self.conversation = project / f"{SESSION}.jsonl"
        self.conversation.write_text(json.dumps({
            "type": "user", "entrypoint": "cli", "timestamp": "2026-01-01T12:00:00Z", "message": {"content": "hello"}}))
        self.age(minutes=10)
        for path, text in ((self.home / ".local/bin/claude", FAKE_CLAUDE),
                           (tools / "systemctl", '#!/bin/bash\necho "$*" >> "$HOME/systemctl-calls"\n'),
                           (tools / "pkill", "#!/bin/bash\n")):
            path.write_text(text)
            path.chmod(0o755)
        self.env = {"HOME": str(self.home), "PATH": f"{tools}:{os.environ['PATH']}", "WAIT_SECONDS": "0",
                    "CONVERSATION": str(self.conversation)}

    def age(self, minutes):
        moment = time.time() - minutes * 60
        os.utime(self.conversation, (moment, moment))

    def run_handover(self, **extra):
        result = subprocess.run([BIN / "nightly-handover.sh", "claude-rc-demo"], env={**self.env, **extra}, timeout=60)
        read = lambda name: (self.home / name).read_text() if (self.home / name).exists() else ""
        return result.returncode, read(".local/state/nightly-handover/claude-rc-demo.log"), read("claude-calls"), read("systemctl-calls")

    def test_notes_then_new_conversation(self):
        code, log, claude, systemctl = self.run_handover()
        self.assertEqual(code, 0)
        self.assertIn("done: claude-rc-demo", log)
        self.assertIn(f"--resume {SESSION} --fork-session", claude)
        self.assertIn("start claude-rc-demo", systemctl)
        self.assertTrue((self.home / ".local/state/rc-launch/demo-test.force").exists())

    def test_nothing_is_closed_when_the_notes_failed(self):
        code, log, claude, systemctl = self.run_handover(ANSWER="I could not finish")
        self.assertEqual(code, 1)
        self.assertIn("NOT cleared", log)
        self.assertNotIn("--session-id", claude)
        self.assertEqual(systemctl, "")

    def test_somebody_works_for_an_hour(self):
        self.age(minutes=0)
        code, log, claude, systemctl = self.run_handover()
        self.assertEqual(code, 0)
        self.assertIn("not interrupted", log)
        self.assertEqual((claude, systemctl), ("", ""))

    def test_somebody_comes_back_while_the_notes_are_written(self):
        code, log, claude, systemctl = self.run_handover(TOUCH_DURING_NOTES="1")
        self.assertEqual(code, 0)
        self.assertIn("in use again", log)
        self.assertNotIn("--session-id", claude)
        self.assertEqual(systemctl, "")

    def test_unused_day_costs_nothing(self):
        self.age(minutes=25 * 60)
        code, log, claude, _ = self.run_handover()
        self.assertEqual(code, 0)
        self.assertIn("unused for 24 h", log)
        self.assertEqual(claude, "")


if __name__ == "__main__":
    unittest.main()
