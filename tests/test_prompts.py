import json
import os
import tempfile
import unittest
from unittest.mock import patch

import narrate


class PromptTests(unittest.TestCase):
    def transcript(self, entries):
        tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".jsonl", delete=False)
        with tmp:
            for entry in entries:
                tmp.write(json.dumps(entry) + "\n")
        self.addCleanup(lambda: os.path.exists(tmp.name) and os.unlink(tmp.name))
        return tmp.name

    def reply(self, md, prompts):
        return {"sid":"fake", "n":0, "count":1, "title":"demo", "app":"claude", "project":"demo",
                "when":"2026-01-01T00:00:00Z", "md":md, "prompts":prompts, "prev":False, "next":False}

    def test_claude_initial_and_intervention_are_safe_and_ordered(self):
        path = self.transcript([
            {"type":"user", "message":{"content":"Pedido longo <script>alert(1)</script> " + "x" * 90}},
            {"type":"assistant", "timestamp":"2026-01-01T00:00:00Z", "message":{"content":[{"type":"text", "text":"Primeira parte"}]}},
            {"type":"user", "message":{"content":"Intervenção dois"}},
            {"type":"assistant", "timestamp":"2026-01-01T00:01:00Z", "message":{"content":[{"type":"text", "text":"Segunda parte"}]}},
        ])
        title, _, turns = narrate.turns(path)
        self.assertEqual(len(turns), 2)
        self.assertTrue(title.startswith("Pedido longo"))
        prompt_render = [narrate.render([self.reply(md, prompts)]) for _, md, prompts in turns]
        self.assertLess(prompt_render[0].index("Pedido longo"), prompt_render[0].index("Primeira parte"))
        self.assertLess(prompt_render[1].index("Intervenção dois"), prompt_render[1].index("Segunda parte"))
        self.assertIn("&lt;script&gt;", prompt_render[0])
        self.assertNotIn("<script>alert", prompt_render[0])
        self.assertIn("class='prompt-text' tabindex='0'", prompt_render[0])

    def test_claude_notifications_continue_reply_and_steer_stays_inline(self):
        def user(text):
            return {"type": "user", "message": {"content": text}}

        def answer(text, reason="end_turn"):
            return {"type": "assistant", "timestamp": text, "message": {
                "stop_reason": reason, "content": [{"type": "text", "text": text}]}}

        notification = user("<task-notification>done</task-notification>")
        path = self.transcript([
            user("Start"), answer("A"), notification, answer("B"), notification, answer("C"),
            notification, answer("D"), notification, answer("E", "tool_use"),
            user("Steer"), answer("F"), user("Next"), answer("G"),
        ])
        _, _, turns = narrate.turns(path)
        self.assertEqual(turns, [
            ("F", "A\n\nB\n\nC\n\nD\n\nE\n\nF", [(0, "Start"), (13, "Steer")]),
            ("G", "G", [(0, "Next")]),
        ])

    def test_codex_promptless_task_then_steer_then_new_request(self):
        def message(role, text):
            block = "input_text" if role == "user" else "output_text"
            return {"type": "response_item", "timestamp": text, "payload": {
                "type": "message", "role": role, "content": [{"type": block, "text": text}]}}

        start = {"type": "event_msg", "payload": {"type": "task_started"}}
        path = self.transcript([
            start, message("user", "Start"), message("assistant", "A"),
            start, message("assistant", "B"), message("user", "Steer"), message("assistant", "C"),
            start, message("user", "Next"), message("assistant", "D"),
        ])
        with patch.object(narrate, "codex_titles", return_value={}):
            _, _, turns = narrate.codex_turns(path)
        self.assertEqual(turns, [
            ("C", "A\n\nB\n\nC", [(0, "Start"), (4, "Steer")]),
            ("D", "D", [(0, "Next")]),
        ])

    def test_codex_filters_metadata_tools_and_drops_unanswered_prompt(self):
        path = self.transcript([
            {"type":"session_meta", "payload":{"id":"fake","cwd":"/tmp/demo","thread_source":"user"}},
            {"type":"response_item", "payload":{"role":"user","content":[{"type":"input_text","text":"# AGENTS.md ignored"},{"type":"input_text","text":"Pedido inicial"}]}},
            {"type":"event_msg", "payload":{"type":"task_started","turn_id":"task-1"}},
            {"type":"response_item", "payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"Resposta A"}]}},
            {"type":"response_item", "payload":{"role":"user","content":[{"type":"input_text","text":"Ajuste <b>"}]}},
            {"type":"response_item", "payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"[external_agent_tool_call: hidden]"},{"type":"output_text","text":"Resposta B"}]}},
            {"type":"response_item", "payload":{"role":"user","content":[{"type":"input_text","text":"Sem resposta"}]}},
            {"type":"event_msg", "payload":{"type":"task_started","turn_id":"task-2"}},
        ])
        with patch.object(narrate, "codex_titles", return_value={}):
            title, _, turns = narrate.codex_turns(path)
        self.assertEqual(len(turns), 1)
        when, md, prompts = turns[0]
        self.assertTrue(title.startswith("Pedido inicial"))
        self.assertEqual([p for _, p in prompts], ["Pedido inicial", "Ajuste <b>"])
        self.assertNotIn("Sem resposta", str(turns))
        rendered = narrate.render([self.reply(md, prompts)])
        self.assertLess(rendered.index("Pedido inicial"), rendered.index("Resposta A"))
        self.assertLess(rendered.index("Resposta A"), rendered.index("Ajuste &lt;b&gt;"))
        self.assertLess(rendered.index("Ajuste &lt;b&gt;"), rendered.index("Resposta B"))
        self.assertNotIn("AGENTS.md ignored", rendered)
        self.assertNotIn("external_agent_tool_call: hidden", rendered)

    def test_imported_codex_turn_and_refresh_revision(self):
        path = self.transcript([
            {"type":"session_meta", "payload":{"id":"fake","cwd":"/tmp/demo","thread_source":"user"}},
            {"type":"response_item", "payload":{"role":"user","content":[{"type":"input_text","text":"Imported prompt"}]}},
            {"type":"event_msg", "payload":{"type":"task_started","turn_id":"external-import-1"}},
            {"type":"response_item", "payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"Imported reply"}]}},
        ])
        with patch.object(narrate, "codex_titles", return_value={}):
            _, _, turns = narrate.codex_turns(path)
        self.assertEqual(turns, [])
        first = self.reply("Answer", [(0, "first")])
        second = self.reply("Answer", [(0, "second")])
        html1, html2 = narrate.render([first]), narrate.render([second])
        self.assertIn("id='fake-0'", html1)
        self.assertIn("id='fake-0'", html2)
        revision1 = html1.split("data-revision='")[1].split("'")[0]
        revision2 = html2.split("data-revision='")[1].split("'")[0]
        self.assertNotEqual(revision1, revision2)

    def test_recent_replies_carries_prompts_into_refresh_payload(self):
        path = self.transcript([])
        stamp = "2026-01-01T00:00:00Z"
        narrate.SESSION_CACHE.clear()
        with patch.object(narrate, "transcripts", return_value=[(path, "claude")]), \
                patch.object(narrate, "turns", return_value=("demo", "demo", [(stamp, "Answer", [(0, "Prompt")])])):
            replies = narrate.recent_replies()
        self.assertEqual(replies[0]["prompts"], [(0, "Prompt")])
        self.assertEqual(replies[0]["n"], 0)

    def test_codex_title_falls_back_to_first_reply(self):
        path = self.transcript([
            {"type":"session_meta", "payload":{"id":"fake","cwd":"/tmp/demo","thread_source":"user"}},
            {"type":"event_msg", "payload":{"type":"task_started","turn_id":"task-1"}},
            {"type":"response_item", "payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"Reply title"}]}},
        ])
        with patch.object(narrate, "codex_titles", return_value={}):
            title, _, turns = narrate.codex_turns(path)
        self.assertEqual(title, "Reply title")
        self.assertEqual(len(turns), 1)

    def test_two_interventions_and_widget_count(self):
        def message(role, text):
            block = "input_text" if role == "user" else "output_text"
            return {"type": "response_item", "timestamp": "2099-01-01T00:00:00Z",
                    "payload": {"type": "message", "role": role, "content": [{"type": block, "text": text}]}}

        path = self.transcript([
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "demo"}},
            message("user", "Initial request"), message("assistant", "First answer"),
            message("user", "Change direction"), message("assistant", "Second answer"),
            message("user", "One last change"), message("assistant", "Final answer"),
        ])
        with patch.object(narrate, "codex_titles", return_value={}), \
                patch.object(narrate, "transcripts", return_value=[(path, "codex")]), \
                patch.object(narrate, "SESSION_CACHE", {}):
            replies = narrate.recent_replies()
            self.assertEqual(sum(narrate.new_since_open().values()), 1)
        self.assertEqual(len(replies), 1)
        html = narrate.render(replies).split("<article ", 1)[1].split("</article>", 1)[0]
        self.assertEqual(html.count("class='prompt'"), 3)
        parts = ["First answer", "Change direction", "Second answer", "One last change", "Final answer"]
        positions = [html.index(text) for text in parts]
        self.assertEqual(positions, sorted(positions))


if __name__ == "__main__":
    unittest.main()
