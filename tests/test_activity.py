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
            ([user("Pedido fictício"), assistant("end_turn")], "finished"),
            ([user("Pedido fictício"), assistant("tool_use")], "working"),
            ([user("Pedido fictício"), assistant("tool_use"), user([{"type": "tool_result", "content": "ok"}])], "working"),
            ([assistant("end_turn"), user("Outro pedido")], "working"),
            ([user("Pedido"), assistant("tool_use"), user([{"type": "text", "text": "[Request interrupted by user]"}])], "interrupted"),
            ([assistant("end_turn"), user("<command-name>/clear</command-name>")], "finished"),
            ([assistant("end_turn"), {"type": "system", "subtype": "stop_hook_summary"}], "finished"),
        ]
        for entries, expected in cases:
            with self.subTest(entries=entries):
                self.assertEqual(narrate.turn_state(self.transcript(entries), "claude"), expected)

    def test_codex_turn_states(self):
        for event, expected in [("task_started", "working"), ("task_complete", "finished"), ("turn_aborted", "interrupted")]:
            self.assertEqual(narrate.turn_state(self.transcript([codex("task_started"), codex(event)]), "codex"), expected)

    def test_questions_wait_until_answered(self):
        ask = assistant("tool_use")
        ask["message"]["content"] = [{"type": "tool_use", "name": "AskUserQuestion"}]
        self.assertEqual(narrate.turn_state(self.transcript([ask]), "claude"), "waiting")
        question = {"type": "response_item", "payload": {"type": "function_call", "name": "request_user_input", "call_id": "a"}}
        answer = {"type": "response_item", "payload": {"type": "function_call_output", "call_id": "a"}}
        self.assertEqual(narrate.turn_state(self.transcript([question]), "codex"), "waiting")
        self.assertEqual(narrate.turn_state(self.transcript([question, answer]), "codex"), "working")

    def test_long_transcript_reads_past_the_tail(self):
        filler = [{"type": "progress", "data": "x" * 1000}] * (narrate.ACTIVITY_TAIL // 1000 + 10)
        path = self.transcript([user("Pedido"), assistant("tool_use")] + filler)
        self.assertEqual(narrate.turn_state(path, "claude"), "working")

    def test_resumed_thread_uses_event_time_even_when_windows_mtime_stays_old(self):
        old = "2025-01-01T00:00:00Z"
        answer = {"type": "response_item", "timestamp": old, "payload": {"type": "message",
                  "role": "assistant", "content": [{"type": "output_text", "text": "Earlier answer"}]}}
        path = self.transcript([{"type": "session_meta", "payload": {"thread_source": "user"}}, answer])
        stamp = os.stat(path)
        started = dict(codex("task_started"), timestamp="2026-01-01T12:00:00Z")
        now = narrate.datetime.fromisoformat("2026-01-01T12:01:00+00:00").timestamp()
        with patch.object(narrate, "transcripts", return_value=[(path, "codex")]), \
                patch.object(narrate, "doc_replies", return_value=[]), \
                patch.object(narrate, "codex_titles", return_value={}), \
                patch.object(narrate.time, "time", return_value=now) as clock:
            self.assertEqual(narrate.recent_replies(), [])
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(started) + "\n" + '{"unfinished":"' + "x" * 9000)
            os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
            self.assertEqual(narrate.recent_replies(1)[0]["when"], old)
            self.assertEqual(list(narrate.activity().values()), ["working"])
            clock.return_value = now + 3600
            self.assertEqual(narrate.recent_replies(1), [])
            self.assertEqual(len(narrate.recent_replies(3)), 1)

    def test_internal_files_do_not_displace_active_threads(self):
        internal = self.transcript([{"type": "session_meta", "payload": {"thread_source": "guardian_review"}}])
        paths = [(internal, "codex")] * 55
        paths.extend((self.transcript([user("Question"), assistant("end_turn")]), "claude") for _ in range(17))
        with patch.object(narrate, "transcripts", return_value=paths), \
                patch.object(narrate, "doc_replies", return_value=[]):
            self.assertEqual(len(list(narrate.active_transcripts(24))), 17)
            self.assertEqual(len(narrate.recent_replies()), 17)

    def test_thread_hours(self):
        self.assertEqual(narrate.thread_hours("foo=1; threadscast_hours=72; a=2"), 72)
        for value in ("", "0", "999", "abc"):
            self.assertEqual(narrate.thread_hours("threadscast_hours=" + value), 24)

    def test_activity_by_age(self):
        busy = [user("Pedido fictício"), assistant("tool_use")]
        fresh = self.transcript(busy)
        quiet = self.transcript(busy, age=narrate.QUIET_SECONDS + 5)
        stale = self.transcript(busy, age=narrate.STALE_SECONDS + 5)
        done = self.transcript([user("Pedido"), assistant("end_turn")])
        sid = lambda p: os.path.splitext(os.path.basename(p))[0]
        files = [(p, "claude") for p in (fresh, quiet, stale, done)]
        with patch.object(narrate, "transcripts", return_value=files):
            self.assertEqual(narrate.activity(), {sid(fresh): "working", sid(quiet): "waiting", sid(done): "finished"})


if __name__ == "__main__":
    unittest.main()
