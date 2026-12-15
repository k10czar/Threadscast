import json
import os
import tempfile
import time
import unittest
from unittest.mock import patch

import narrate


def assistant(stop_reason):
    return {"type": "assistant", "message": {"stop_reason": stop_reason, "content": [{"type": "text", "text": "Ok"}]}}


def user(content):
    return {"type": "user", "message": {"content": content}}


def codex(event):
    return {"type": "event_msg", "payload": {"type": event}}


class ActivityTests(unittest.TestCase):
    def transcript(self, entries, age=0):
        tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".jsonl", delete=False)
        with tmp:
            for entry in entries:
                tmp.write(json.dumps(entry) + "\n")
        self.addCleanup(lambda: os.path.exists(tmp.name) and os.unlink(tmp.name))
        stamp = time.time() - age
        os.utime(tmp.name, (stamp, stamp))
        return tmp.name

    def test_claude_turn_states(self):
        cases = [
            ([user("Pedido fictício"), assistant("end_turn")], False),
            ([user("Pedido fictício"), assistant("tool_use")], True),
            ([user("Pedido fictício"), assistant("tool_use"), user([{"type": "tool_result", "content": "ok"}])], True),
            ([assistant("end_turn"), user("Outro pedido")], True),
            ([user("Pedido"), assistant("tool_use"), user([{"type": "text", "text": "[Request interrupted by user]"}])], False),
            ([assistant("end_turn"), user("<command-name>/clear</command-name>")], False),
            ([assistant("end_turn"), {"type": "system", "subtype": "stop_hook_summary"}], False),
        ]
        for entries, expected in cases:
            with self.subTest(entries=entries):
                self.assertEqual(narrate.turn_open(self.transcript(entries), "claude"), expected)

    def test_codex_turn_states(self):
        self.assertTrue(narrate.turn_open(self.transcript([codex("task_complete"), codex("task_started")]), "codex"))
        self.assertFalse(narrate.turn_open(self.transcript([codex("task_started"), codex("task_complete")]), "codex"))
        self.assertFalse(narrate.turn_open(self.transcript([codex("task_started"), codex("turn_aborted")]), "codex"))

    def test_long_transcript_reads_past_the_tail(self):
        filler = [{"type": "progress", "data": "x" * 1000}] * (narrate.ACTIVITY_TAIL // 1000 + 10)
        path = self.transcript([user("Pedido"), assistant("tool_use")] + filler)
        self.assertTrue(narrate.turn_open(path, "claude"))

    def test_activity_by_age(self):
        busy = [user("Pedido fictício"), assistant("tool_use")]
        fresh = self.transcript(busy)
        quiet = self.transcript(busy, age=narrate.QUIET_SECONDS + 5)
        stale = self.transcript(busy, age=narrate.STALE_SECONDS + 5)
        done = self.transcript([user("Pedido"), assistant("end_turn")])
        sid = lambda p: os.path.splitext(os.path.basename(p))[0]
        files = [(p, "claude") for p in (fresh, quiet, stale, done)]
        with patch.object(narrate, "transcripts", return_value=files):
            self.assertEqual(narrate.activity(), {sid(fresh): "working", sid(quiet): "waiting"})


if __name__ == "__main__":
    unittest.main()
