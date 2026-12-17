import json
import os
import tempfile
import unittest
from unittest.mock import patch

import narrate


class DocsTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        patcher = patch.object(narrate, "DOCS_FILE", os.path.join(self.dir.name, "profile", "docs.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        narrate.DOC_CACHE.clear()

    def write(self, name, text):
        path = os.path.join(self.dir.name, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_lone_opening_h1_is_the_title_and_the_rest_is_one_body(self):
        title, body = narrate.md_document(
            "# Plano\n\nIntro curta.\n\n## Um\nTexto um\n### Detalhe\nMais\n\n## Dois\nTexto dois\n")
        self.assertEqual(title, "Plano")
        self.assertEqual(body, "Intro curta.\n\n## Um\nTexto um\n### Detalhe\nMais\n\n## Dois\nTexto dois")

    def test_several_h1_give_no_title_and_stay_in_the_body(self):
        self.assertEqual(narrate.md_document("# A\nx\n# B\ny\n"), (None, "# A\nx\n# B\ny"))

    def test_front_matter_dropped_and_headings_in_code_are_not_titles(self):
        title, body = narrate.md_document("---\ntitle: x\n---\n```\n# not a title\n```\nok\n")
        self.assertIsNone(title)
        self.assertEqual(body, "```\n# not a title\n```\nok")

    def test_no_headings_is_the_whole_text(self):
        self.assertEqual(narrate.md_document("só texto\n\noutro parágrafo"), (None, "só texto\n\noutro parágrafo"))

    def test_add_remove_and_replies_in_order(self):
        path = self.write("notas.md", "# Notas\n## A\na\n## B\nb\n## C\nc\n")
        sid, error = narrate.add_doc('"' + path + '"')  # Windows' Copy as path adds quotes
        self.assertEqual(error, "")
        self.assertEqual(narrate.add_doc(path)[0], sid)  # adding twice keeps one entry
        with open(narrate.DOCS_FILE, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)), 1)
        replies = narrate.doc_replies()
        self.assertEqual(len(replies), 1)  # the whole file is one card
        self.assertEqual(replies[0]["md"], "## A\na\n## B\nb\n## C\nc")
        self.assertEqual((replies[0]["title"], replies[0]["app"], replies[0]["count"]), ("Notas", "md", 1))
        with patch.object(narrate, "transcripts", return_value=[]):
            listed = narrate.recent_replies()
        self.assertEqual(len(listed), 1)
        page = narrate.render(listed)
        self.assertIn(">document<", page)
        self.assertNotIn("section 1 of", page)
        self.assertIn('id="add-doc"', page)
        self.assertIn('class="source-pair"', page)  # the + shares the Docs button's pill
        self.assertIn("docs-files", page)  # Docs shows files open, not usage
        self.assertEqual(page.count("data-usage-source="), len(narrate.CHAT_SOURCES))
        narrate.remove_doc(sid)
        self.assertEqual(narrate.doc_replies(), [])

    def test_add_refuses_other_files(self):
        self.assertEqual(narrate.add_doc(self.write("a.txt", "x"))[1], "Pick a .md or .markdown file.")
        self.assertTrue(narrate.add_doc(os.path.join(self.dir.name, "missing.md"))[1].startswith("File not found"))
        self.assertTrue(narrate.add_doc("")[1])
        big = self.write("big.md", "x" * (narrate.DOC_MAX_BYTES + 1))
        self.assertEqual(narrate.add_doc(big)[1], "The file is larger than 1 MB.")

    def test_edit_is_picked_up_and_missing_file_skipped(self):
        path = self.write("x.md", "## A\na\n")
        narrate.add_doc(path)
        self.assertEqual(narrate.doc_replies()[0]["md"], "## A\na")
        self.write("x.md", "## A\na\n## B\nb, a longer file\n")
        replies = narrate.doc_replies()
        self.assertEqual(len(replies), 1)
        self.assertIn("## B", replies[0]["md"])
        os.remove(path)
        self.assertEqual(narrate.doc_replies(), [])

    def test_empty_file_gives_no_card(self):
        narrate.add_doc(self.write("vazio.md", "# Só título\n"))
        self.assertEqual(narrate.doc_replies(), [])
