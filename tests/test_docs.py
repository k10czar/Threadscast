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

    def test_lone_h1_is_the_title_and_h2_splits(self):
        title, sections = narrate.md_sections(
            "# Plano\n\nIntro curta.\n\n## Um\nTexto um\n### Detalhe\nMais\n\n## Dois\nTexto dois\n")
        self.assertEqual(title, "Plano")
        self.assertEqual(sections, ["Intro curta.", "## Um\nTexto um\n### Detalhe\nMais", "## Dois\nTexto dois"])

    def test_several_h1_split_and_no_title(self):
        title, sections = narrate.md_sections("# A\nx\n# B\ny\n")
        self.assertIsNone(title)
        self.assertEqual(sections, ["# A\nx", "# B\ny"])

    def test_headings_in_code_and_front_matter_are_ignored(self):
        title, sections = narrate.md_sections(
            "---\ntitle: x\n---\n## Uso\n```\n## not a heading\n```\n## Fim\nok\n")
        self.assertIsNone(title)
        self.assertEqual(len(sections), 2)
        self.assertIn("## not a heading", sections[0])

    def test_no_headings_is_one_section(self):
        self.assertEqual(narrate.md_sections("só texto\n\noutro parágrafo"), (None, ["só texto\n\noutro parágrafo"]))

    def test_add_remove_and_replies_in_order(self):
        path = self.write("notas.md", "# Notas\n## A\na\n## B\nb\n## C\nc\n")
        sid, error = narrate.add_doc('"' + path + '"')  # Windows' Copy as path adds quotes
        self.assertEqual(error, "")
        self.assertEqual(narrate.add_doc(path)[0], sid)  # adding twice keeps one entry
        with open(narrate.DOCS_FILE, encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)), 1)
        replies = narrate.doc_replies()
        self.assertEqual([r["md"].splitlines()[0] for r in replies], ["## A", "## B", "## C"])
        self.assertEqual({(r["title"], r["app"], r["count"]) for r in replies}, {("Notas", "md", 3)})
        with patch.object(narrate, "transcripts", return_value=[]):
            listed = narrate.recent_replies()
        self.assertEqual([r["n"] for r in listed], [0, 1, 2])  # same time stamp: document order
        self.assertTrue(listed[0]["next"] and not listed[0]["prev"])
        page = narrate.render(listed)
        self.assertIn("section 1 of 3", page)
        self.assertIn('id="add-doc"', page)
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
        self.assertEqual(len(narrate.doc_replies()), 1)
        self.write("x.md", "## A\na\n## B\nb, a longer file\n")
        self.assertEqual(len(narrate.doc_replies()), 2)
        os.remove(path)
        self.assertEqual(narrate.doc_replies(), [])


if __name__ == "__main__":
    unittest.main()
