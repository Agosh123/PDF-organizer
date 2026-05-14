[README.md](https://github.com/user-attachments/files/27744544/README.md)
# PDF Organiser

A modern, lightweight desktop tool for visually reorganising PDF pages — built with Python and Tkinter.
Developed for **personal use**.

---

## Features

- **Open & Preview** — Load any PDF and instantly browse page thumbnails with a live preview panel
- **Drag & Drop** — Drag thumbnails to reorder pages, or drop a PDF file directly onto the window
- **Multi-select** — Click, Ctrl+click, or Shift+click to select multiple pages at once
- **Move & Rotate** — Move pages up/down or rotate 90°/180°/270° with toolbar buttons or right-click menu
- **Delete Pages** — Remove unwanted pages instantly
- **Extract Pages** — Save a selection of pages as a separate PDF, using checkboxes or a page range (e.g. `1, 3, 5-8`)
- **Insert PDF** — Merge another PDF into any position within the current document
- **Page Numbers** — Stamp page numbers on save, with control over position, font size, and start number
- **Multiple Themes** — Switch between Dark Purple, Midnight Blue, Forest, Light, and Mocha themes
- **Save As** — Export the reorganised PDF with a progress indicator

---

## Requirements

```
pip install pypdf pymupdf pillow tkinterdnd2
```

Python 3.10 or later is recommended.

---

## Usage

```
python pdf_organiser_modern_7_1.py
```

Place `icon.ico` in the same folder as the script for the custom window and taskbar icon.

### Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl + O` | Open PDF |
| `Ctrl + S` | Save As |
| `Ctrl + A` | Select All |
| `Delete` | Delete selected pages |
| `Alt + ↑` | Move page up |
| `Alt + ↓` | Move page down |
| `Right-click` | Context menu |

---

## Built With

- [Python](https://www.python.org/) — core language
- [Tkinter](https://docs.python.org/3/library/tkinter.html) + [tkinterdnd2](https://github.com/pmgagne/tkinterdnd2) — UI and drag-and-drop
- [PyMuPDF (fitz)](https://pymupdf.readthedocs.io/) — PDF rendering and thumbnail generation
- [pypdf](https://pypdf.readthedocs.io/) — PDF reading and writing
- [Pillow](https://python-pillow.org/) — image processing

---

## Screenshot

> _Add a screenshot here by uploading an image to the repo and referencing it:_
> `![PDF Organiser Screenshot](screenshot.png)`

---

## License

Internal tool — developed for personal use. Not licensed for public distribution.
