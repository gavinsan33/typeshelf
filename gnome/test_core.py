"""python3 gnome/test_core.py"""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

tmp = tempfile.TemporaryDirectory()
os.environ["XDG_DATA_HOME"] = tmp.name
import core  # noqa: E402


class Core(unittest.TestCase):
    def test_matches(self):
        for want, typed in (("’", "'"), ("—", "-"), ("\n", " "), ("\n", "\n"), ("é", "e"), ("œ", "o"), ("«", "<")):
            self.assertTrue(core.matches(want, typed), (want, typed))
        self.assertFalse(core.matches("é", "e", exact=True))
        self.assertTrue(core.matches("’", "'", exact=True))
        self.assertFalse(core.matches("a", "b"))

    def test_session_drops_idle_time(self):
        now = [100.0]
        s = core.Session(["abcde"], clock=lambda: now[0])
        for c in "abXde":
            s.type(c)
            now[0] += 1
        now[0] += 60
        self.assertTrue(s.finished)
        self.assertEqual(s.seconds(), 4)
        self.assertEqual(s.score(), {"wpm": 12, "acc": 80})

    def test_every_classic_loads(self):
        for b in core.classics():
            book = core.load_book(b["id"])
            self.assertEqual([c["pages"] for c in b["chapters"]], [len(c["pages"]) for c in book["chapters"]])
            self.assertTrue(core.cover_path(b["id"]))

    def test_mark_earlier_keeps_scores(self):
        s = core.State()
        s.finish("x", 0, 0, {"wpm": 50, "acc": 99})
        self.assertEqual(s.mark_earlier("x", [{"pages": [1, 1]}, {"pages": [1, 1]}], 1, 1), 2)
        self.assertEqual(core.State().average("x", "wpm"), 50)

    def test_epub(self):
        path = Path(tmp.name) / "a.epub"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("META-INF/container.xml", '<container xmlns="urn:x"><rootfiles><rootfile full-path="O/c.opf"/></rootfiles></container>')
            z.writestr("O/c.opf", '<package xmlns="urn:o" xmlns:dc="urn:d"><metadata><dc:title>T &amp; U</dc:title><dc:creator>A</dc:creator></metadata>'
                       '<manifest><item id="i" href="cov.png" media-type="image/png" properties="cover-image"/><item id="a" href="a%20b.xhtml"/></manifest>'
                       '<spine><itemref idref="a"/></spine></package>')
            z.writestr("O/cov.png", b"img")
            z.writestr("O/a b.xhtml", "<html><head><title>no</title></head><body><h2>One</h2><blockquote><p>Caf&eacute; <i>x</i></p></blockquote><p>" + "word " * 60 + "</p></body></html>")
        book = core.import_epub(path)
        data = core.load_book(book)
        self.assertEqual((data["title"], data["author"], data["chapters"][0]["title"]), ("T & U", "A", "One"))
        self.assertEqual(data["chapters"][0]["pages"][0][0], "Café x")
        self.assertEqual(core.cover_path(book).read_bytes(), b"img")
        core.delete_book(core.State(), book)
        self.assertEqual(core.my_books(), [])
        path.write_text("nope")
        self.assertRaises(ValueError, core.parse_epub, path)

    def test_gender(self):
        self.assertIn((3, 9, "f"), list(core.gender_runs("la maison")))


if __name__ == "__main__":
    unittest.main()
