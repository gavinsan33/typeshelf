#!/usr/bin/python3
"""Typeshelf: typing practice on public-domain books, for GNOME."""
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk, Pango  # noqa: E402

import core  # noqa: E402

APP_ID = "io.github.gavinsan33.Typeshelf"
CSS = """
.typing { background: none; font-family: Literata, serif; font-weight: 600; }
.cover { border-radius: 6px; background: alpha(currentColor, .1); }
progressbar.thin > trough, progressbar.thin > trough > progress { min-height: 4px; }
"""


def icon_button(icon, tip, callback):
    b = Gtk.Button(icon_name=icon, tooltip_text=tip, focus_on_click=False)
    b.connect("clicked", lambda _b: callback())
    return b


def label(text, *classes, **props):
    return Gtk.Label(label=text, css_classes=list(classes), **props)


def cover(book, width, height):
    path = core.cover_path(book)
    pic = None
    if path:
        try:
            pic = Gtk.Picture(paintable=Gdk.Texture.new_from_filename(str(path)), content_fit=Gtk.ContentFit.COVER)
        except GLib.Error:  # unsupported image format
            pass
    if not pic:
        pic = Gtk.Image(icon_name="accessories-dictionary-symbolic", pixel_size=48)
    pic.set_size_request(width, height)
    pic.add_css_class("cover")
    pic.set_overflow(Gtk.Overflow.HIDDEN)
    return Adw.Clamp(child=pic, maximum_size=width, unit=Adw.LengthUnit.PX, halign=Gtk.Align.CENTER, valign=Gtk.Align.START)


class LibraryPage(Adw.NavigationPage):
    def __init__(self, app):
        super().__init__(title="Typeshelf", tag="library")
        self.app = app
        header = Adw.HeaderBar()
        header.pack_start(icon_button("list-add-symbolic", "Import EPUB", self.choose))
        header.pack_end(icon_button("help-about-symbolic", "About Typeshelf", self.about))
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.toasts = Adw.ToastOverlay(child=self.scroll)
        view = Adw.ToolbarView(content=self.toasts)
        view.add_top_bar(header)
        self.set_child(view)
        self.connect("showing", lambda _p: self.refresh())

    def refresh(self):
        mine, classics = core.my_books(), core.classics()
        by_id = {b["id"]: b for b in mine + classics}
        recent = [by_id[i] for i in self.app.state.recent if i in by_id][:4]
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=12, margin_bottom=24, margin_start=12, margin_end=12)
        for title, books in (("Continue", recent), ("My Books", mine), ("Classics", classics)):
            if books:
                box.append(label(title, "title-4", xalign=0, margin_start=12, margin_top=12))
                flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, max_children_per_line=6, halign=Gtk.Align.START,
                                   min_children_per_line=2, column_spacing=6, row_spacing=6)
                for b in books:
                    flow.append(self.card(b))
                flow.connect("child-activated", lambda _f, c: self.app.open_book(c.book))
                box.append(flow)
        where = self.scroll.get_vadjustment().get_value()
        self.scroll.set_child(Adw.Clamp(child=box, maximum_size=1000))
        GLib.idle_add(lambda: self.scroll.get_vadjustment().set_value(where) or False)

    def card(self, b):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                      margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        box.append(cover(b["id"], 120, 177))
        for text, cls in ((b["title"], "heading"), (b["author"], "dim-label")):
            box.append(label(text, cls, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1, hexpand=True, tooltip_text=text))
        if done := len(self.app.state.done(b["id"])):
            box.append(Gtk.ProgressBar(fraction=min(1, done / b["pages"]), css_classes=["thin"]))
        box.set_size_request(138, -1)
        child = Gtk.FlowBoxChild(child=box)
        child.book = b["id"]
        child.update_property([Gtk.AccessibleProperty.LABEL], [f"{b['title']}, {b['author']}"])
        return child

    def choose(self):
        epub = Gtk.FileFilter(name="EPUB books", mime_types=["application/epub+zip"], suffixes=["epub"])
        dialog = Gtk.FileDialog(title="Import EPUB", default_filter=epub)
        dialog.open_multiple(self.app.win, None, self.chosen)

    def chosen(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
        except GLib.Error:  # dismissed
            return
        for f in files:
            try:
                core.import_epub(f.get_path())
            except (ValueError, OSError) as e:
                self.toasts.add_toast(Adw.Toast(use_markup=False, title=f"{f.get_basename()}: {e}"))
        self.refresh()

    def about(self):
        Adw.AboutDialog(application_name="Typeshelf", application_icon=APP_ID, developer_name="Gavin Sanders",
                        version="1.0.0", website="https://github.com/gavinsan33/typeshelf",
                        comments="Practice typing on great literature.\n\nBooks from Project Gutenberg. French noun "
                                 "genders from Wiktionary and Lexique 3.83 (CC BY-SA 4.0).").present(self.app.win)


class BookPage(Adw.NavigationPage):
    def __init__(self, app, book_id):
        self.app, self.id, self.book = app, book_id, core.load_book(book_id)
        super().__init__(title=self.book["title"], tag="book")
        header = Adw.HeaderBar()
        if book_id.startswith("c-"):
            header.pack_end(icon_button("user-trash-symbolic", "Delete book", self.delete))
        self.view = Adw.ToolbarView()
        self.view.add_top_bar(header)
        self.set_child(self.view)
        self.connect("showing", lambda _p: self.refresh())

    def refresh(self):
        done, chapters = self.app.state.done(self.id), self.book["chapters"]
        todo = [[p for p in range(len(c["pages"])) if f"{i}/{p}" not in done] for i, c in enumerate(chapters)]
        total = sum(len(c["pages"]) for c in chapters)
        read = total - sum(map(len, todo))
        wpm, acc = self.app.state.average(self.id, "wpm"), self.app.state.average(self.id, "acc")

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER, hexpand=True)
        info.append(label(self.book["title"], "title-2", xalign=0, wrap=True))
        info.append(label(self.book["author"], "dim-label", xalign=0, wrap=True))
        facts = f"{read} of {total} pages" + (f" · {wpm} WPM · {acc}%" if wpm is not None else "")
        info.append(label(facts, "numeric", xalign=0, wrap=True))
        info.append(Gtk.ProgressBar(fraction=read / total, css_classes=["thin"]))
        nxt = next(((i, t[0]) for i, t in enumerate(todo) if t), (0, 0))
        text = "Start" if not read else "Continue" if read < total else "Start Again"
        go = Gtk.Button(label=text, css_classes=["suggested-action", "pill"], halign=Gtk.Align.START, margin_top=6)
        go.connect("clicked", lambda _b: self.app.open_typing(self, *nxt))
        info.append(go)
        head = Gtk.Box(spacing=18)
        head.append(cover(self.id, 120, 177))
        head.append(info)

        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        for i, c in enumerate(chapters):
            n = len(c["pages"])
            row = Adw.ActionRow(title=GLib.markup_escape_text(c["title"]), activatable=True)
            left = len(todo[i])
            row.add_suffix(Gtk.Image(icon_name="object-select-symbolic", tooltip_text="Done") if not left
                           else label(f"{n - left} / {n}" if left < n else str(n), "dim-label", "numeric"))
            row.connect("activated", lambda _r, i=i, p=(todo[i] or [0])[0]: self.app.open_typing(self, i, p))
            rows.append(row)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                      margin_top=24, margin_bottom=24, margin_start=12, margin_end=12)
        box.append(head)
        box.append(rows)
        self.view.set_content(Gtk.ScrolledWindow(child=Adw.Clamp(child=box), hscrollbar_policy=Gtk.PolicyType.NEVER))

    def delete(self):
        d = Adw.AlertDialog(heading="Delete Book?", body="The book and its progress will be removed.")
        d.add_response("cancel", "Cancel")
        d.add_response("delete", "Delete")
        d.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)

        def answered(_d, response):
            if response == "delete":
                core.delete_book(self.app.state, self.id)
                self.app.nav.pop()
        d.connect("response", answered)
        d.present(self.app.win)


class PageText(Gtk.TextView):
    """Read-only text with a thin line cursor at `caret`. Never takes focus, so TypingPage gets every key."""
    __gtype_name__ = "TypeshelfPageText"

    def __init__(self):
        super().__init__(editable=False, cursor_visible=False, focusable=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                         css_classes=["typing"], top_margin=24, bottom_margin=120, left_margin=18, right_margin=18,
                         pixels_inside_wrap=8, pixels_below_lines=24)
        self.caret, self.color = None, Gdk.RGBA()

    def do_snapshot_layer(self, layer, snapshot):
        if layer == Gtk.TextViewLayer.ABOVE_TEXT and self.caret is not None:
            r = self.get_iter_location(self.get_buffer().get_iter_at_offset(self.caret))
            snapshot.append_color(self.color, Graphene.Rect().init(r.x - 1, r.y, 2, r.height))


class TypingPage(Adw.NavigationPage):
    def __init__(self, app, book_page, ch, pg):
        super().__init__(title="Typing", tag="typing")
        self.app, self.id, self.chapters = app, book_page.id, book_page.book["chapters"]
        self.heading = Adw.WindowTitle()
        self.prev = icon_button("go-previous-symbolic", "Previous Page", lambda: self.load(*self.neighbour(-1)))
        self.next = icon_button("go-next-symbolic", "Next Page", lambda: self.load(*self.neighbour(1)))
        header = Adw.HeaderBar(title_widget=self.heading)
        header.pack_end(self.settings_button())
        header.pack_end(icon_button("view-refresh-symbolic", "Restart Page", lambda: self.load(self.ch, self.pg)))
        header.pack_end(self.next)
        header.pack_end(self.prev)

        self.text = PageText()
        self.buffer = self.text.get_buffer()
        self.tags = {n: self.buffer.create_tag(n) for n in ("todo", "todo-m", "todo-f", "ok", "ok-m", "ok-f", "bad")}
        self.font = Gtk.CssProvider()
        self.text.get_style_context().add_provider(self.font, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
                                         child=Adw.ClampScrollable(child=self.text, maximum_size=720))
        self.result = label("", "title-3", "numeric")
        self.go = Gtk.Button(css_classes=["suggested-action"], focus_on_click=False)
        self.go.connect("clicked", lambda _b: self.advance())
        done = Gtk.Box(spacing=18, halign=Gtk.Align.CENTER, margin_top=12, margin_bottom=12)
        done.append(self.result)
        done.append(self.go)
        self.view = Adw.ToolbarView(reveal_bottom_bars=False, bottom_bar_style=Adw.ToolbarStyle.RAISED)
        self.view.add_top_bar(header)
        self.view.add_bottom_bar(done)

        # The input method context turns dead keys, compose sequences and IBus input into committed text.
        self.pad = Gtk.Box(focusable=True)
        self.pad.append(self.scroll)
        self.scroll.set_hexpand(True)
        self.im = Gtk.IMMulticontext()
        self.im.connect("commit", self.on_commit)
        self.pad.connect("realize", lambda w: self.im.set_client_widget(w))
        self.pad.connect("unrealize", lambda _w: self.im.set_client_widget(None))
        keys = Gtk.EventControllerKey()
        keys.set_im_context(self.im)
        keys.connect("key-pressed", self.on_key)
        self.pad.add_controller(keys)
        self.view.set_content(self.pad)
        self.set_child(self.view)

        self.style = Adw.StyleManager.get_default()
        handler = self.style.connect("notify::dark", lambda *_: self.recolor())
        timer = GLib.timeout_add_seconds(1, self.tick)
        self.connect("shown", lambda _p: self.pad.grab_focus())
        self.connect("hidden", lambda _p: (self.style.disconnect(handler), GLib.source_remove(timer)))
        self.recolor()
        self.resize()
        self.load(ch, pg)

    # ---------- settings ----------
    def settings_button(self):
        s = self.app.state.settings
        rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
        size = Adw.SpinRow.new_with_range(12, 40, 1)
        size.set_title("Text Size")
        size.set_value(s["size"])
        size.connect("notify::value", lambda r, _p: self.set("size", int(r.get_value())))
        rows.append(size)
        for key, title, sub in (("exact", "Exact French Characters", "Off: é types as e, « as <"),
                                ("gender", "Color French Nouns", "Blue masculine, pink feminine")):
            row = Adw.SwitchRow(title=title, subtitle=GLib.markup_escape_text(sub), active=s[key])
            row.connect("notify::active", lambda r, _p, key=key: self.set(key, r.get_active()))
            rows.append(row)
        self.mark = Adw.ButtonRow(title="Mark Earlier Pages Done")
        self.mark.connect("activated", lambda _r: self.mark_earlier())
        rows.append(self.mark)
        rows.set_size_request(320, -1)
        pop = Gtk.Popover(child=rows)
        # idle: GTK hands focus back to the gear button right after "closed"
        pop.connect("closed", lambda _p: GLib.idle_add(lambda: self.pad.grab_focus() and False))
        return Gtk.MenuButton(icon_name="emblem-system-symbolic", tooltip_text="Typing Settings", popover=pop)

    def set(self, key, value):
        self.app.state.settings[key] = value
        self.app.state.save()
        self.session.exact = self.app.state.settings["exact"]
        self.resize()
        if key == "gender":
            self.paint_all()

    def mark_earlier(self):
        n = self.app.state.mark_earlier(self.id, self.chapters, self.ch, self.pg)
        self.mark.set_title(f"Marked {n} Done" if n else "Already Done")

    def resize(self):
        self.font.load_from_string(f".typing {{ font-size: {self.app.state.settings['size']}px; }}")

    def recolor(self):
        dark = self.style.get_dark()
        todo, ok, bad, m, f, caret = (("#8c8c8c", "#f2f2f2", "#ff6b81", "#6aa6ff", "#ff8fb8", "#6fd08c") if dark
                                      else ("#8a8a8a", "#1d1d1d", "#d1344f", "#2f74d0", "#d03d7e", "#2f9d55"))

        def mix(a, b, share):
            a, b = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
            return "#" + "".join(f"{round(x * share + y * (1 - share)):02x}" for x, y in zip(a, b))
        for name, color in {"todo": todo, "todo-m": mix(todo, m, .55), "todo-f": mix(todo, f, .55), "ok": ok,
                            "ok-m": mix(ok, m, .6), "ok-f": mix(ok, f, .6), "bad": bad}.items():
            self.tags[name].props.foreground = color
        shade = Gdk.RGBA()
        shade.parse(bad)
        shade.alpha = .2
        self.tags["bad"].props.background_rgba = shade
        self.text.color.parse(caret)
        self.text.queue_draw()

    # ---------- pages ----------
    def neighbour(self, step):
        ch, pg = self.ch, self.pg + step
        if pg < 0:
            ch -= 1
            pg = len(self.chapters[ch]["pages"]) - 1 if ch >= 0 else 0
        elif pg >= len(self.chapters[ch]["pages"]):
            ch, pg = ch + 1, 0
        return (ch, pg) if 0 <= ch < len(self.chapters) else None

    def load(self, ch, pg):
        self.ch, self.pg = ch, pg
        self.session = core.Session(self.chapters[ch]["pages"][pg], self.app.state.settings["exact"])
        # Paragraph ends get a visible space to mark, so buffer offsets run ahead of text positions.
        self.offsets, n = [], 0
        for c in self.session.chars:
            self.offsets.append(n)
            n += 2 if c == "\n" else 1
        self.buffer.set_text(self.session.chars.replace("\n", " \n"))
        self.prev.set_sensitive(self.neighbour(-1) is not None)
        self.next.set_sensitive(self.neighbour(1) is not None)
        self.mark.set_title("Mark Earlier Pages Done")
        self.view.set_reveal_bottom_bars(False)
        self.heading.set_title(self.chapters[ch]["title"])
        self.paint_all()
        self.tick()
        self.move_caret()
        self.pad.grab_focus()

    def advance(self):
        if where := self.neighbour(1):
            self.load(*where)
        else:
            self.app.nav.pop()

    def paint_all(self):
        s = self.session
        self.gender = {}
        if self.app.state.settings["gender"]:
            for a, b, g in core.gender_runs(s.chars):
                self.gender.update(dict.fromkeys(range(a, b), f"-{g}"))
        for i in range(len(s.chars)):
            self.paint(i)

    def paint(self, i):
        s, at = self.session, self.offsets[i]
        want, tag = s.chars[i], "todo" + self.gender.get(i, "")
        if i < s.pos:
            tag = "ok" + self.gender.get(i, "") if s.ok(i) else "bad"
            if tag == "bad" and want != "\n" and s.typed[i][0] != "\n":
                want = s.typed[i][0]  # show what was typed
        if want == "\n":
            want = " "
        a, b = self.buffer.get_iter_at_offset(at), self.buffer.get_iter_at_offset(at + 1)
        if self.buffer.get_text(a, b, True) != want:
            self.buffer.delete(a, b)
            self.buffer.insert(self.buffer.get_iter_at_offset(at), want)
            a, b = self.buffer.get_iter_at_offset(at), self.buffer.get_iter_at_offset(at + 1)
        self.buffer.remove_all_tags(a, b)
        self.buffer.apply_tag(self.tags[tag], a, b)

    def move_caret(self):
        s = self.session
        self.text.caret = None if s.finished else self.offsets[s.pos]
        if not s.finished:
            mark = self.buffer.get_insert()
            if not self.buffer.get_has_selection():
                self.buffer.place_cursor(self.buffer.get_iter_at_offset(self.text.caret))
            else:
                self.buffer.move_mark(mark, self.buffer.get_iter_at_offset(self.text.caret))
                self.buffer.move_mark(self.buffer.get_selection_bound(), self.buffer.get_iter_at_offset(self.text.caret))
            self.text.scroll_to_mark(mark, 0, True, 0, .45)
        self.text.queue_draw()

    # ---------- typing ----------
    def on_key(self, _c, keyval, _code, mods):
        if mods & Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_c, Gdk.KEY_C):
            self.buffer.copy_clipboard(self.get_clipboard())
            return True
        if mods & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK | Gdk.ModifierType.SUPER_MASK):
            return False
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.advance() if self.session.finished else self.type("\n")
            return True
        if keyval == Gdk.KEY_BackSpace:
            if not self.session.finished and self.session.pos:
                self.session.backspace()
                self.paint(self.session.pos)
                self.move_caret()
            return True
        return False

    def on_commit(self, _im, text):
        for c in core.unicodedata.normalize("NFC", text):
            if c.isprintable():
                self.type(c)

    def type(self, char):
        s = self.session
        if s.finished:
            return
        s.type(char)
        self.paint(s.pos - 1)
        self.move_caret()
        if s.finished:
            score = s.score()
            self.app.state.finish(self.id, self.ch, self.pg, score)
            self.tick()
            self.result.set_label(f"{score['wpm']} WPM · {score['acc']}%")
            self.go.set_label("Next Page (Enter)" if self.neighbour(1) else "Back to Chapters (Enter)")
            self.view.set_reveal_bottom_bars(True)

    def tick(self):
        if not self.session.finished or not self.view.get_reveal_bottom_bars():
            score = self.session.score()
            page = f"Page {self.pg + 1} of {len(self.chapters[self.ch]['pages'])}"
            self.heading.set_subtitle(page + (f" · {score['wpm']} WPM · {score['acc']}%" if score else ""))
        return True


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.win = None

    def do_activate(self):
        if self.win:
            return self.win.present()
        self.state = core.State()
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.nav = Adw.NavigationView()
        self.win = Adw.ApplicationWindow(application=self, title="Typeshelf", default_width=960, default_height=720,
                                         width_request=360, height_request=400, content=self.nav)
        for name, keys, run in (("quit", "<Control>q", self.quit), ("close", "<Control>w", self.win.close)):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", lambda _a, _p, run=run: run())
            self.add_action(action)
            self.set_accels_for_action(f"app.{name}", [keys])
        self.nav.add(LibraryPage(self))
        self.win.present()

    def open_book(self, book):
        self.nav.push(BookPage(self, book))

    def open_typing(self, book_page, ch, pg):
        self.state.opened(book_page.id)
        self.nav.push(TypingPage(self, book_page, ch, pg))


if __name__ == "__main__":
    GLib.set_prgname(APP_ID)
    sys.exit(App().run(sys.argv))
