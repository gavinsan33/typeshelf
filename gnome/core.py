"""Typeshelf data and typing logic, no GTK. Mirrors app.js / epub.js."""
import json
import os
import posixpath
import re
import time
import unicodedata
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
SHARE = HERE if (HERE / "books").is_dir() else HERE.parent  # installed, or running from the repo
HOME = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "typeshelf"
MY_BOOKS = HOME / "books"
PAGE_CHARS = 1500
IDLE = 5  # seconds; longer gaps between keystrokes don't count as typing time


def read_json(path):
    return json.loads(Path(path).read_text("utf-8"))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    tmp.replace(path)


# ---------- state: same shapes as the website's localStorage ----------
class State:
    def __init__(self):
        self.path = HOME / "state.json"
        data = {}
        if self.path.exists():
            try:
                data = read_json(self.path)
            except ValueError:  # keep the unreadable file instead of overwriting it
                self.path.replace(self.path.with_suffix(".corrupt"))
        self.progress = data.get("progress", {})  # {book: {"ch/p": {wpm, acc} | {skipped}}}
        self.recent = data.get("recent", [])
        self.settings = {"exact": False, "size": 17, "gender": False, **data.get("settings", {})}

    def save(self):
        write_json(self.path, {"progress": self.progress, "recent": self.recent, "settings": self.settings})

    def done(self, book):
        return self.progress.get(book, {})

    def opened(self, book):
        self.recent = [book, *(b for b in self.recent if b != book)][:12]
        self.save()

    def finish(self, book, ch, pg, score):
        self.progress.setdefault(book, {})[f"{ch}/{pg}"] = score
        self.save()

    def mark_earlier(self, book, chapters, ch, pg):
        """Mark every page before ch/pg done, without scores. Returns how many were new."""
        done, n = self.progress.setdefault(book, {}), 0
        for c, chapter in enumerate(chapters[: ch + 1]):
            for p in range(pg if c == ch else len(chapter["pages"])):
                if f"{c}/{p}" not in done:
                    done[f"{c}/{p}"] = {"skipped": True}
                    n += 1
        self.save()
        return n

    def average(self, book, key):
        vals = [v[key] for v in self.done(book).values() if v.get(key) is not None]
        return round(sum(vals) / len(vals)) if vals else None


# ---------- books ----------
def classics():
    return [{**b, "pages": sum(c["pages"] for c in b["chapters"])} for b in read_json(SHARE / "books/index.json")]


def my_books():
    out = []
    for path in sorted(MY_BOOKS.glob("c-*.json"), reverse=True):
        try:
            b = read_json(path)
            out.append({"id": path.stem, "title": b["title"], "author": b["author"],
                        "pages": sum(len(c["pages"]) for c in b["chapters"])})
        except (ValueError, KeyError, OSError):
            continue
    return out


def load_book(book):
    return read_json((MY_BOOKS if book.startswith("c-") else SHARE / "books") / f"{book}.json")


def cover_path(book):
    path = MY_BOOKS / f"{book}.cover" if book.startswith("c-") else SHARE / "covers" / f"{book}.jpg"
    return path if path.exists() else None


def delete_book(state, book):
    for ext in ("json", "cover"):
        (MY_BOOKS / f"{book}.{ext}").unlink(missing_ok=True)
    state.progress.pop(book, None)
    state.recent = [b for b in state.recent if b != book]
    state.save()


def paginate(paras):
    pages, cur, size = [], [], 0
    for p in paras:
        if cur and size + len(p) > PAGE_CHARS:
            pages.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += len(p)
    return pages + [cur] if cur else pages


def import_epub(path):
    book, cover = parse_epub(path)
    book_id = f"c-{time.time_ns() // 1000}"
    if cover:
        MY_BOOKS.mkdir(parents=True, exist_ok=True)
        (MY_BOOKS / f"{book_id}.cover").write_bytes(cover)
    write_json(MY_BOOKS / f"{book_id}.json", book)
    return book_id


# ---------- EPUB ----------
class _Text(HTMLParser):
    HEADINGS = {"h1", "h2", "h3"}
    BLOCKS = HEADINGS | {"p", "h4", "h5", "h6", "li", "pre", "blockquote", "dd", "dt", "td", "div", "section", "body"}
    SKIP = {"head", "script", "style"}

    def __init__(self):
        super().__init__()
        self.paras, self.heading, self.buf, self.skip = [], None, [], 0

    def flush(self, tag=None):
        text = " ".join("".join(self.buf).split())
        self.buf = []
        if text:
            self.paras.append(text)
            if tag in self.HEADINGS and not self.heading:
                self.heading = text

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCKS:
            self.flush()
        elif tag == "br":
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCKS:
            self.flush(tag)

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def parse_epub(path):
    """Returns ({title, author, chapters}, cover bytes or None). Raises ValueError with a readable message."""
    try:
        with zipfile.ZipFile(path) as z:
            return _parse(z)
    except zipfile.BadZipFile:
        raise ValueError("Not an EPUB file") from None
    except (KeyError, AttributeError, ElementTree.ParseError, RuntimeError, NotImplementedError):
        raise ValueError("Damaged or protected EPUB") from None


def _parse(z):
    opf_path = ElementTree.fromstring(z.read("META-INF/container.xml")).find(".//{*}rootfile").get("full-path")
    opf = ElementTree.fromstring(z.read(opf_path))
    names = set(z.namelist())

    def resolve(href):
        href = posixpath.normpath(posixpath.join(posixpath.dirname(opf_path), href.split("#")[0]))
        return href if href in names else unquote(href)

    def meta(tag):
        el = opf.find(f".//{{*}}{tag}")
        return " ".join("".join(el.itertext()).split()) if el is not None else ""

    items = {i.get("id"): i for i in opf.iterfind(".//{*}manifest/{*}item")}
    chapters = []
    for ref in opf.iterfind(".//{*}spine/{*}itemref"):
        item = items.get(ref.get("idref"))
        if item is None or ref.get("linear") == "no":
            continue
        doc = _Text()
        doc.feed(z.read(resolve(item.get("href"))).decode("utf-8", "replace"))
        doc.close()
        doc.flush()
        paras = doc.paras[1:] if doc.heading and doc.paras[0] == doc.heading else doc.paras
        if sum(map(len, paras)) < 200:  # cover, title page, nav
            continue
        chapters.append({"title": (doc.heading or f"Section {len(chapters) + 1}")[:80], "pages": paginate(paras)})
    if not chapters:
        raise ValueError("No readable text found in EPUB")

    images = [i for i in items.values() if (i.get("media-type") or "").startswith("image/")]
    declared = next((m.get("content") for m in opf.iterfind(".//{*}meta") if m.get("name") == "cover"), None)
    def rank(i):
        return ("cover-image" in (i.get("properties") or "").split(), bool(declared) and i.get("id") == declared,
                "cover" in f"{i.get('id')} {i.get('href')}".lower())
    cover = max(images, key=rank, default=None)
    data = None
    if cover is not None and any(rank(cover)) and resolve(cover.get("href")) in names:
        data = z.read(resolve(cover.get("href")))
    return {"title": meta("title") or "Untitled", "author": meta("creator") or "Unknown", "chapters": chapters}, data


# ---------- typing ----------
# Typographic characters always map to their keyboard look-alike.
EQUIV = {"‘": "'", "’": "'", "ʼ": "'", "“": '"', "”": '"', "—": "-", "–": "-", "‐": "-", "…": ".",
         "\n": " ", "\u00a0": " ", "\u202f": " ", "\u2009": " "}
# French letters map to the nearest English key unless "exact characters" is on.
LATIN = {"«": "<", "»": ">", "œ": "o", "Œ": "O", "æ": "a", "Æ": "A"}


def matches(expected, typed, exact=False):
    if expected == typed:
        return True
    if expected in EQUIV:
        return EQUIV[expected] == typed
    if exact:
        return False
    plain = LATIN.get(expected) or "".join(
        c for c in unicodedata.normalize("NFD", expected) if not unicodedata.combining(c))
    return plain == typed


class Session:
    """One attempt at one page."""

    def __init__(self, paras, exact=False, clock=time.monotonic):
        self.chars = unicodedata.normalize("NFC", "\n".join(paras))
        self.exact, self.clock = exact, clock
        self.typed = []
        self.keystrokes = self.errors = 0
        self.active, self.last = 0.0, None

    @property
    def pos(self):
        return len(self.typed)

    @property
    def finished(self):
        return self.pos >= len(self.chars)

    def ok(self, i):
        return matches(self.chars[i], self.typed[i][0], self.typed[i][1])

    def _touch(self):
        self.active, self.last = self.seconds(), self.clock()

    def seconds(self):
        gap = self.clock() - self.last if self.last is not None else 0
        return self.active + (gap if gap <= IDLE else 0)

    def type(self, char):
        self._touch()
        self.keystrokes += 1
        self.typed.append((char, self.exact))  # later toggling "exact" doesn't rewrite history
        if not self.ok(self.pos - 1):
            self.errors += 1

    def backspace(self):
        self._touch()
        if self.typed:
            self.typed.pop()

    def score(self):
        if not self.keystrokes:
            return None
        correct = sum(self.ok(i) for i in range(self.pos))
        return {"wpm": round(correct / 5 / max(self.seconds() / 60, 1 / 60)),
                "acc": round(100 * (self.keystrokes - self.errors) / self.keystrokes)}


# ---------- French noun genders ----------
_genders = None


def gender_runs(text):
    """Yields (start, end, "m" | "f") for each noun with a known gender."""
    global _genders
    if _genders is None:
        _genders = {w: g for g, words in read_json(SHARE / "fr-gender.json").items() if g in "mf" for w in words.split()}
    for m in re.finditer(r"[^\W\d_]+", text):
        if g := _genders.get(m[0].lower()):
            yield m.start(), m.end(), g
