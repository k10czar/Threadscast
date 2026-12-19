"""Check static GitHub Pages navigation without a live network."""
from html.parser import HTMLParser
from pathlib import Path
import unittest
import wave
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1] / "docs"
BASE = "https://k10czar.github.io/Threadscast/"
LANGS = {"en": "", "pt-BR": "pt-br/", "es": "es/"}


class Page(HTMLParser):
    def __init__(self, file):
        super().__init__()
        self.links = []
        self.ids = set()
        self.alternates = {}
        self.languages = {}
        self.metadata = {}
        self.feed(file.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            self.metadata[attrs.get("property") or attrs.get("name")] = attrs.get("content")
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "html":
            self.language = attrs["lang"]
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = attrs["href"]
        if "hreflang" in attrs:
            targets = self.languages if tag == "a" else self.alternates
            targets[attrs["hreflang"]] = attrs["href"]
        for key in ("src", "href"):
            if key in attrs:
                self.links.append(attrs[key])


class SiteTests(unittest.TestCase):
    def test_sharing_uses_orbit_artwork(self):
        image = "threadscast-ahead.jpg"
        self.assertTrue((ROOT / image).is_file())
        for file in ROOT.rglob("index.html"):
            with self.subTest(file=file):
                meta = Page(file).metadata
                self.assertEqual(meta["og:image"], BASE + image)
                self.assertEqual(meta["twitter:image"], meta["og:image"])
                self.assertIn("Listen. Monitor. Stay ahead.", meta["og:image:alt"])
                self.assertIn('<small lang="en">Listen. Monitor. Stay ahead.</small>',
                              file.read_text(encoding="utf-8"))
                self.assertEqual(meta["twitter:image:alt"], meta["og:image:alt"])

    def test_local_audio_demos(self):
        for prefix in LANGS.values():
            with self.subTest(prefix=prefix):
                folder = ROOT / prefix
                page = Page(folder / "index.html")
                self.assertIn("sample.wav", page.links)
                with wave.open(str(folder / "sample.wav")) as clip:
                    self.assertGreater(clip.getnframes(), clip.getframerate())
                    self.assertTrue(any(clip.readframes(clip.getnframes())))

    def test_language_links_keep_the_same_guide(self):
        pages = {file.relative_to(ROOT).as_posix().removesuffix("index.html").rstrip("/"): Page(file)
                 for file in ROOT.rglob("index.html")}
        sitemap = ElementTree.parse(ROOT / "sitemap.xml")
        self.assertEqual({p.canonical for p in pages.values()},
                         {loc.text for loc in sitemap.findall(".//{*}loc")})
        for path, page in pages.items():
            with self.subTest(path=path):
                url = BASE + (path + "/" if path else "")
                self.assertEqual(page.canonical, url)
                slug = url.removeprefix(BASE + LANGS[page.language])
                expected = {lang: BASE + prefix + slug for lang, prefix in LANGS.items()}
                self.assertEqual(page.alternates, {**expected, "x-default": expected["en"]})
                self.assertEqual({k: urljoin(url, v) for k, v in page.languages.items()}, expected)
                for link in page.links:
                    target = urljoin(url, link)
                    if not target.startswith(BASE):
                        continue
                    parsed = urlsplit(target[len(BASE):])
                    if parsed.path and not parsed.path.endswith("/"):
                        self.assertTrue((ROOT / parsed.path).is_file(), link)
                    else:
                        dest = pages[parsed.path.rstrip("/")]
                        if parsed.fragment:
                            self.assertIn(parsed.fragment, dest.ids)
