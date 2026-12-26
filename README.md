# Typeshelf

Personal typing-practice site modeled on typelit.io: type through public-domain books page by page, with live WPM/accuracy and progress saved in `localStorage`. Static HTML/JS, served by GitHub Pages.

- Add or change books in `tools/build_books.py`, then run `python3 tools/build_books.py` (downloads texts and covers from Project Gutenberg into `books/` and `covers/`).
- Local preview: `python3 -m http.server`.
- Custom tab: upload EPUBs (DRM-free) or paste text. Books are stored in IndexedDB, progress in localStorage, both only in this browser.

## French noun gender coloring

`fr-gender.json` maps French nouns to a gender for the optional gender tint in the typing settings. Gender data is derived from Wiktionary (via [kaikki.org](https://kaikki.org), CC BY-SA) and filtered with [Lexique 3.83](http://www.lexique.org) (CC BY-SA 4.0). Rebuild it with `tools/build_gender.py`.

## GNOME app (Fedora)

`gnome/` holds a native GTK 4 / libadwaita version that uses the same books, covers and gender data. It works offline and keeps its own progress in `~/.local/share/typeshelf`; it does not sync with the website.

- Build: `sudo dnf install rpm-build python3-devel desktop-file-utils appstream`, then `gnome/build-rpm.sh`.
- Install: `sudo dnf install ./gnome/dist/typeshelf-*.noarch.rpm`.
- Run without installing: `/usr/bin/python3 gnome/typeshelf.py`. Tests: `python3 gnome/test_core.py`.
