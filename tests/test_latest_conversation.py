"""python3 -m unittest discover -s tests   (no network, no Claude needed: fake conversation files)"""
import importlib.util
import json
import pathlib
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).parent.parent / "bin" / "latest-conversation.py"
spec = importlib.util.spec_from_file_location("latest_conversation", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def message(time, entrypoint="cli", text="hello", kind="user"):
    return {"type": kind, "entrypoint": entrypoint, "timestamp": f"2026-01-01T{time}Z", "message": {"content": text}}


class LatestConversation(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def write(self, name, *entries):
        path = pathlib.Path(self.dir.name, f"{name}.jsonl")
        path.write_text("\n".join(json.dumps(e) for e in entries) + "\nnot json\n")

    def test_newest_message_wins_not_newest_file(self):
        self.write("today", message("12:00:00"))
        self.write("old-but-just-opened", message("08:00:00"), {"type": "system", "entrypoint": "cli"})
        self.assertEqual(module.latest(self.dir.name), "today")

    def test_handover_copy_is_ignored(self):
        self.write("today", message("12:00:00"))
        self.write("copy", message("12:00:00"), message("21:30:00", "sdk-cli", f"21:30, {module.MARKER}. Write down"))
        self.assertEqual(module.latest(self.dir.name), "today")

    def test_automation_is_ignored(self):
        self.write("today", message("12:00:00"))
        self.write("script", message("13:00:00", "sdk-cli"))
        self.assertEqual(module.latest(self.dir.name), "today")

    def test_conversation_opened_by_the_handover_counts_once_used(self):
        self.write("yesterday", message("08:00:00"))
        self.write("today", message("09:00:00", "sdk-cli", "New day session"), message("10:00:00"))
        self.assertEqual(module.latest(self.dir.name), "today")

    def test_fresh_conversation_is_kept_when_it_is_the_known_one(self):
        self.write("yesterday", message("08:00:00"))
        self.write("fresh", message("21:35:00", "sdk-cli", "New day session"))
        self.assertEqual(module.latest(self.dir.name), "yesterday")
        self.assertEqual(module.latest(self.dir.name, "fresh"), "fresh")

    def test_empty_folder(self):
        self.assertEqual(module.latest(self.dir.name), "")


if __name__ == "__main__":
    unittest.main()
