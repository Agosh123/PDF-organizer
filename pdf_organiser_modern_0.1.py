"""
PDF Organiser  v4  (Modern UI)
==============================
  • Open PDF  |  drag-&-drop file to open
  • Thumbnail grid  – click to select, Ctrl/Shift+click for multi-select
  • Drag thumbnails to reorder  (5 px threshold so clicks stay clean)
  • Right-click context menu  – Move Up / Down / Rotate / Extract / Delete
  • Toolbar  – Up / Down / Rotate / Delete / Extract / Select All / Clear All
  • Extract dialog  – tick thumbnails OR type page ranges  (e.g. 1,3,5-8)
  • Insert another PDF at any position
  • Live preview panel  (click thumbnail, no drag interference)
  • Save As

Requirements:
    pip install pypdf pymupdf pillow tkinterdnd2
"""

import ctypes
import os
import platform
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Optional

import fitz
from PIL import Image, ImageTk
from pypdf import PdfReader, PdfWriter
from tkinterdnd2 import DND_FILES, TkinterDnD

# ── themes ─────────────────────────────────────────────────────────────────────
THEMES = {
    "Dark Purple": {
        "BG": "#0e0e16", "SURFACE": "#161622", "CARD": "#1c1c2e",
        "ACCENT": "#7c74ff", "ACCENT2": "#a9a3ff",
        "SUCCESS": "#2dd4a8", "DANGER": "#ff6b6b", "WARNING": "#ffcf5e",
        "TEXT": "#e8e8f8", "SUBTEXT": "#8888b0", "BORDER": "#28283e",
        "DRAG_HL": "#ff9f43", "THUMB_BG": "#22223a",
    },
    "Midnight Blue": {
        "BG": "#0a0f1e", "SURFACE": "#111827", "CARD": "#1e2a3a",
        "ACCENT": "#38bdf8", "ACCENT2": "#7dd3fc",
        "SUCCESS": "#34d399", "DANGER": "#f87171", "WARNING": "#fbbf24",
        "TEXT": "#e2e8f0", "SUBTEXT": "#64748b", "BORDER": "#1e3a5f",
        "DRAG_HL": "#f97316", "THUMB_BG": "#162032",
    },
    "Forest": {
        "BG": "#0d1a0d", "SURFACE": "#132013", "CARD": "#1a2e1a",
        "ACCENT": "#4ade80", "ACCENT2": "#86efac",
        "SUCCESS": "#22d3ee", "DANGER": "#f87171", "WARNING": "#facc15",
        "TEXT": "#dcfce7", "SUBTEXT": "#6b7280", "BORDER": "#1e3a1e",
        "DRAG_HL": "#fb923c", "THUMB_BG": "#162616",
    },
    "Light": {
        "BG": "#f1f5f9", "SURFACE": "#ffffff", "CARD": "#e2e8f0",
        "ACCENT": "#6366f1", "ACCENT2": "#818cf8",
        "SUCCESS": "#10b981", "DANGER": "#ef4444", "WARNING": "#f59e0b",
        "TEXT": "#1e293b", "SUBTEXT": "#64748b", "BORDER": "#cbd5e1",
        "DRAG_HL": "#f97316", "THUMB_BG": "#e2e8f0",
    },
    "Mocha": {
        "BG": "#1a1208", "SURFACE": "#251a0e", "CARD": "#30220f",
        "ACCENT": "#d4a96a", "ACCENT2": "#e8c99a",
        "SUCCESS": "#7fbf7f", "DANGER": "#c0504d", "WARNING": "#e6b84a",
        "TEXT": "#f5e6c8", "SUBTEXT": "#9e8c6a", "BORDER": "#4a3620",
        "DRAG_HL": "#ff8c42", "THUMB_BG": "#2a1c0c",
    },
}

# ── active palette (mutable globals, updated by _apply_theme) ──────────────────
_T = THEMES["Light"]
BG       = _T["BG"]
SURFACE  = _T["SURFACE"]
CARD     = _T["CARD"]
ACCENT   = _T["ACCENT"]
ACCENT2  = _T["ACCENT2"]
SUCCESS  = _T["SUCCESS"]
DANGER   = _T["DANGER"]
WARNING  = _T["WARNING"]
TEXT     = _T["TEXT"]
SUBTEXT  = _T["SUBTEXT"]
BORDER   = _T["BORDER"]
DRAG_HL  = _T["DRAG_HL"]
THUMB_BG = _T["THUMB_BG"]

THUMB_W  = 120
THUMB_H  = 156
PREV_W   = 420           # initial preview width (resizable via sash)
PREV_H   = 560
DRAG_THR = 5             # pixels moved before a press becomes a drag

# Virtual-scroll: only render thumbnails within this many pixels of the viewport
VIRTUAL_SCROLL_BUFFER = 300   # px above/below visible area to pre-render

FONT     = "Segoe UI"    # main UI font


def _apply_theme(name: str):
    """Copy a theme palette into the module-level colour globals."""
    global BG, SURFACE, CARD, ACCENT, ACCENT2, SUCCESS, DANGER, WARNING
    global TEXT, SUBTEXT, BORDER, DRAG_HL, THUMB_BG
    t = THEMES[name]
    BG, SURFACE, CARD  = t["BG"], t["SURFACE"], t["CARD"]
    ACCENT, ACCENT2    = t["ACCENT"], t["ACCENT2"]
    SUCCESS, DANGER, WARNING = t["SUCCESS"], t["DANGER"], t["WARNING"]
    TEXT, SUBTEXT      = t["TEXT"], t["SUBTEXT"]
    BORDER             = t["BORDER"]
    DRAG_HL            = t["DRAG_HL"]
    THUMB_BG           = t["THUMB_BG"]



# ══════════════════════════════════════════════════════════════════════════════
# Windows-11-style rounded button drawn on a Canvas
# ══════════════════════════════════════════════════════════════════════════════
class W11Button(tk.Canvas):
    """
    A fully custom button that draws a rounded-rectangle pill with smooth
    hover/press animations – no OS chrome at all.
    """
    _RADIUS   = 6      # corner radius
    _ANIM_MS  = 12     # animation step interval ms
    _ANIM_STP = 18     # brightness step per frame

    def __init__(self, parent, text, command,
                 bg_color=None, fg_color="#ffffff",
                 hover_color=None, press_color=None,
                 font_spec=None, padx=14, pady=6,
                 width=None, **kw):
        self._bg0   = bg_color    or ACCENT
        self._bg1   = hover_color or ACCENT2
        self._bg2   = press_color or BORDER
        self._fg    = fg_color
        self._cmd   = command
        self._text  = text
        self._fspec = font_spec   or (FONT, 9, "bold")
        self._padx  = padx
        self._pady  = pady
        self._cur   = self._bg0   # current fill colour
        self._anim_job = None

        # measure text to size the canvas
        tmp = tk.Label(parent, text=text, font=self._fspec)
        tw  = tmp.winfo_reqwidth();  th = tmp.winfo_reqheight()
        tmp.destroy()
        cw = (width * 7 if width else tw) + padx * 2
        ch = th + pady * 2

        super().__init__(parent, width=cw, height=ch,
                         bg=parent.cget("bg"),
                         highlightthickness=0, bd=0,
                         cursor="hand2", **kw)

        self._rect = self.create_rounded_rect(0, 0, cw, ch,
                                              self._RADIUS, fill=self._bg0)
        self._lbl  = self.create_text(cw // 2, ch // 2, text=text,
                                      font=self._fspec, fill=self._fg,
                                      anchor="center")

        self.bind("<Enter>",          self._on_enter)
        self.bind("<Leave>",          self._on_leave)
        self.bind("<ButtonPress-1>",  self._on_press)
        self.bind("<ButtonRelease-1>",self._on_release)

    # ── drawing helpers ───────────────────────────────────────────────────────

    def create_rounded_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1+r, y1, x2-r, y1, x2, y1, x2, y1+r,
               x2, y2-r, x2, y2, x2-r, y2, x1+r, y2,
               x1, y2, x1, y2-r, x1, y1+r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _set_color(self, color):
        self._cur = color
        self.itemconfig(self._rect, fill=color, outline=color)

    # ── animation ─────────────────────────────────────────────────────────────

    def _animate_to(self, target):
        if self._anim_job:
            self.after_cancel(self._anim_job)
        self._do_animate(self._cur, target)

    def _do_animate(self, cur, target):
        if cur == target:
            return
        try:
            c = self._step_color(cur, target)
            self._set_color(c)
            self._anim_job = self.after(self._ANIM_MS,
                                        lambda: self._do_animate(c, target))
        except Exception:
            self._set_color(target)

    @staticmethod
    def _step_color(cur, target):
        def _parse(h):
            h = h.lstrip("#")
            if len(h) == 3:
                h = "".join(c*2 for c in h)
            return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
        def _fmt(r, g, b):
            return f"#{r:02x}{g:02x}{b:02x}"
        cr, cg, cb = _parse(cur)
        tr, tg, tb = _parse(target)
        step = W11Button._ANIM_STP
        nr = cr + max(-step, min(step, tr - cr))
        ng = cg + max(-step, min(step, tg - cg))
        nb = cb + max(-step, min(step, tb - cb))
        return _fmt(nr, ng, nb)

    # ── events ────────────────────────────────────────────────────────────────

    def _on_enter(self, _e):
        self._animate_to(self._bg1)

    def _on_leave(self, _e):
        self._animate_to(self._bg0)

    def _on_press(self, _e):
        self._set_color(self._bg2)

    def _on_release(self, _e):
        self._animate_to(self._bg1)
        if self._cmd:
            self._cmd()

    # ── public API (mirrors tk.Button) ───────────────────────────────────────

    def configure(self, **kw):
        if "bg" in kw:
            self._bg0 = kw.pop("bg")
            self._set_color(self._bg0)
        if "fg" in kw:
            self._fg = kw.pop("fg")
            self.itemconfig(self._lbl, fill=self._fg)
        if "text" in kw:
            self._text = kw.pop("text")
            self.itemconfig(self._lbl, text=self._text)
        if "state" in kw:
            state = kw.pop("state")
            self._fg = SUBTEXT if state == "disabled" else "#ffffff"
            self.itemconfig(self._lbl, fill=self._fg)
        if kw:
            super().configure(**kw)

    def update_parent_bg(self, color):
        """Call after theme change so the canvas background matches the parent."""
        super().configure(bg=color)


def _apply_ttk_style():
    """Apply a flat, dark-friendly ttk style for Scrollbar and Progressbar."""
    style = ttk.Style()
    style.theme_use("clam")

    style.configure("Vertical.TScrollbar",
                    troughcolor=BG, background=BORDER,
                    darkcolor=BORDER, lightcolor=BORDER,
                    bordercolor=BG, arrowcolor=SUBTEXT,
                    relief="flat", arrowsize=14, width=10)
    style.map("Vertical.TScrollbar",
              background=[("active", ACCENT), ("pressed", ACCENT2)])

    style.configure("Horizontal.TScrollbar",
                    troughcolor=BG, background=BORDER,
                    darkcolor=BORDER, lightcolor=BORDER,
                    bordercolor=BG, arrowcolor=SUBTEXT,
                    relief="flat", arrowsize=14, width=10)
    style.map("Horizontal.TScrollbar",
              background=[("active", ACCENT), ("pressed", ACCENT2)])

    style.configure("W11.Horizontal.TProgressbar",
                    troughcolor=CARD, background=ACCENT,
                    darkcolor=ACCENT, lightcolor=ACCENT,
                    bordercolor=BG, relief="flat", thickness=4)


def _win11_round_corners(hwnd):
    """Ask DWM to apply rounded corners on Windows 11 (no-op on other OS)."""
    if platform.system() != "Windows":
        return
    try:
        DWMWA_WINDOW_CORNER_PREFERENCE = 33
        DWMWCP_ROUND = 2
        value = ctypes.c_int(DWMWCP_ROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# ══════════════════════════════════════════════════════════════════════════════
class PageEntry:
    def __init__(self, source_path: str, page_index: int, rotation: int = 0):
        self.source_path = source_path
        self.page_index  = page_index
        self.rotation    = rotation % 360


# ══════════════════════════════════════════════════════════════════════════════
# Extract dialog – lets user tick pages AND/OR type a range string
# ══════════════════════════════════════════════════════════════════════════════
class ExtractDialog(tk.Toplevel):
    """Returns a sorted list of 0-based page indices, or None if cancelled."""

    def __init__(self, parent, pages: list[PageEntry],
                 fitz_cache: dict, thumb_cache: dict,
                 preselected: set[int]):
        super().__init__(parent)
        self.title("Extract Pages")
        self.configure(bg=SURFACE)
        self.resizable(True, True)
        self.geometry("700x560")
        self.grab_set()

        self._pages       = pages
        self._fitz_cache  = fitz_cache
        self._thumb_cache = thumb_cache
        self._checked     = {i: tk.BooleanVar(value=(i in preselected))
                             for i in range(len(pages))}
        self.result: Optional[list[int]] = None

        self._build()
        self.wait_window()

    def _build(self):
        # ── header ──────────────────────────────────────────────────────────
        tk.Label(self, text="Extract Pages",
                 font=(FONT, 15, "bold"), bg=SURFACE, fg=ACCENT,
                 pady=12).pack(fill="x")

        tk.Label(self,
                 text="Tick pages below  and / or  type a range in the box  "
                      "(e.g.  1, 3, 5-8, 10)",
                 font=(FONT, 9), bg=SURFACE, fg=SUBTEXT).pack(pady=(0, 8))

        # ── range entry ──────────────────────────────────────────────────────
        row = tk.Frame(self, bg=SURFACE)
        row.pack(fill="x", padx=18, pady=(0, 10))
        tk.Label(row, text="Page range:", font=(FONT, 9, "bold"),
                 bg=SURFACE, fg=TEXT).pack(side="left")
        self._range_var = tk.StringVar()
        entry = tk.Entry(row, textvariable=self._range_var,
                         font=(FONT, 10),
                         bg=CARD, fg=TEXT, insertbackground=TEXT,
                         relief="flat", highlightthickness=1,
                         highlightbackground=BORDER, width=30)
        entry.pack(side="left", padx=10, ipady=5)
        W11Button(row, text="Apply range →",
                  command=self._apply_range,
                  bg_color=ACCENT, fg_color="#fff",
                  hover_color=ACCENT2, press_color=BORDER,
                  font_spec=(FONT, 9, "bold"), padx=10, pady=2).pack(side="left")
        W11Button(row, text="Clear all",
                  command=self._clear_checks,
                  bg_color=CARD, fg_color=SUBTEXT,
                  hover_color=BORDER, press_color=BORDER,
                  font_spec=(FONT, 9), padx=10, pady=2).pack(side="left", padx=6)

        # ── scrollable thumbnail grid ────────────────────────────────────────
        frame_outer = tk.Frame(self, bg=BG, bd=0, relief="flat",
                               highlightthickness=1, highlightbackground=BORDER)
        frame_outer.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        canvas = tk.Canvas(frame_outer, bg=BG, highlightthickness=0)
        vsb = ttk.Scrollbar(frame_outer, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=BG)
        cw = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",
                    lambda e: canvas.itemconfig(cw, width=e.width))

        cols = max(1, 660 // (THUMB_W + 20))
        for idx, entry in enumerate(self._pages):
            r, c = divmod(idx, cols)
            self._make_thumb(inner, idx, entry, r, c)

        # ── footer buttons ───────────────────────────────────────────────────
        foot = tk.Frame(self, bg=SURFACE)
        foot.pack(fill="x", padx=18, pady=12)
        self._sel_count = tk.StringVar(value=self._count_label())
        tk.Label(foot, textvariable=self._sel_count,
                 font=(FONT, 9), bg=SURFACE, fg=SUBTEXT).pack(side="left")
        W11Button(foot, text="Cancel", command=self.destroy,
                  bg_color=CARD, fg_color=TEXT,
                  hover_color=BORDER, press_color=BORDER,
                  font_spec=(FONT, 10), padx=14, pady=6
                  ).pack(side="right", padx=6)
        W11Button(foot, text="  Extract →  ", command=self._confirm,
                  bg_color=SUCCESS, fg_color=BG,
                  hover_color="#5eeac4", press_color="#3ecfaa",
                  font_spec=(FONT, 10, "bold"), padx=14, pady=6
                  ).pack(side="right")

    def _make_thumb(self, parent, idx, entry, row, col):
        key = (entry.source_path, entry.page_index, entry.rotation)
        if key not in self._thumb_cache:
            doc  = self._fitz_cache[entry.source_path]
            page = doc.load_page(entry.page_index)
            mat  = fitz.Matrix(0.18, 0.18).prerotate(entry.rotation)
            pix  = page.get_pixmap(matrix=mat, alpha=False)
            img  = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            img.thumbnail((THUMB_W, THUMB_H), Image.LANCZOS)
            bg = Image.new("RGB", (THUMB_W, THUMB_H), THUMB_BG)
            bg.paste(img, ((THUMB_W - img.width) // 2,
                           (THUMB_H - img.height) // 2))
            self._thumb_cache[key] = ImageTk.PhotoImage(bg)
        tk_img = self._thumb_cache[key]

        cell = tk.Frame(parent, bg=BG, padx=4, pady=4)
        cell.grid(row=row, column=col, padx=5, pady=5)

        img_lbl = tk.Label(cell, image=tk_img, bg=BG, cursor="hand2")
        img_lbl.image = tk_img
        img_lbl.pack()

        cb = tk.Checkbutton(cell, variable=self._checked[idx],
                            text=f"p{entry.page_index + 1}",
                            font=(FONT, 7),
                            bg=BG, fg=SUBTEXT, selectcolor=CARD,
                            activebackground=BG,
                            command=self._on_check)
        cb.pack()
        img_lbl.bind("<Button-1>", lambda _e, i=idx: self._toggle(i))

    def _toggle(self, idx):
        self._checked[idx].set(not self._checked[idx].get())
        self._on_check()

    def _on_check(self):
        self._sel_count.set(self._count_label())

    def _count_label(self):
        n = sum(v.get() for v in self._checked.values())
        return f"{n} page{'s' if n != 1 else ''} selected"

    def _apply_range(self):
        """Parse range string and tick the matching checkboxes."""
        raw = self._range_var.get().strip()
        if not raw:
            return
        indices = _parse_page_range(raw, len(self._pages))
        if indices is None:
            messagebox.showerror("Bad range",
                                 "Could not parse the page range.\n"
                                 "Use format like:  1, 3, 5-8, 10",
                                 parent=self)
            return
        for i, var in self._checked.items():
            var.set(i in indices)
        self._on_check()

    def _clear_checks(self):
        for var in self._checked.values():
            var.set(False)
        self._on_check()

    def _confirm(self):
        selected = sorted(i for i, v in self._checked.items() if v.get())
        if not selected:
            messagebox.showinfo("Nothing selected",
                                "Please select at least one page.", parent=self)
            return
        self.result = selected
        self.destroy()


# ══════════════════════════════════════════════════════════════════════════════
# Page Number Dialog
# ══════════════════════════════════════════════════════════════════════════════
class PageNumberDialog(tk.Toplevel):
    """Configure page number stamp settings: position, font, start number."""

    def __init__(self, parent, current_settings: dict):
        super().__init__(parent)
        self.title("Add Page Numbers")
        self.configure(bg=SURFACE)
        self.resizable(False, False)
        self.geometry("460x480")
        self.grab_set()

        self.result: dict | None = None
        self._settings = current_settings.copy()
        self._build()
        self.wait_window()

    def _build(self):
        # ── header ──────────────────────────────────────────────────────────
        tk.Label(self, text="Page Number Settings",
                 font=(FONT, 15, "bold"), bg=SURFACE, fg=ACCENT,
                 pady=14).pack(fill="x")

        body = tk.Frame(self, bg=SURFACE)
        body.pack(fill="both", expand=True, padx=28, pady=4)

        # ── enable toggle ────────────────────────────────────────────────────
        self._enabled_var = tk.BooleanVar(value=self._settings.get("enabled", False))
        enable_row = tk.Frame(body, bg=SURFACE)
        enable_row.pack(fill="x", pady=(0, 14))
        tk.Checkbutton(enable_row, text="  Add page numbers when saving",
                       variable=self._enabled_var,
                       font=(FONT, 10, "bold"),
                       bg=SURFACE, fg=TEXT, selectcolor=CARD,
                       activebackground=SURFACE, activeforeground=TEXT,
                       command=self._toggle_state).pack(side="left")

        # ── vertical position ────────────────────────────────────────────────
        self._v_var = tk.StringVar(value=self._settings.get("v_pos", "bottom"))
        v_frame = tk.LabelFrame(body, text="  Vertical Position  ",
                                font=(FONT, 9, "bold"),
                                bg=SURFACE, fg=SUBTEXT, labelanchor="nw",
                                bd=1, relief="flat",
                                highlightthickness=1, highlightbackground=BORDER)
        v_frame.pack(fill="x", pady=6)
        for val, lbl in [("top", "Top"), ("bottom", "Bottom")]:
            tk.Radiobutton(v_frame, text=lbl, variable=self._v_var, value=val,
                           font=(FONT, 10), bg=SURFACE, fg=TEXT,
                           selectcolor=CARD, activebackground=SURFACE,
                           activeforeground=TEXT).pack(
                           side="left", padx=18, pady=8)

        # ── horizontal position ──────────────────────────────────────────────
        self._h_var = tk.StringVar(value=self._settings.get("h_pos", "center"))
        h_frame = tk.LabelFrame(body, text="  Horizontal Position  ",
                                font=(FONT, 9, "bold"),
                                bg=SURFACE, fg=SUBTEXT, labelanchor="nw",
                                bd=1, relief="flat",
                                highlightthickness=1, highlightbackground=BORDER)
        h_frame.pack(fill="x", pady=6)
        for val, lbl in [("left", "Left"), ("center", "Center"), ("right", "Right")]:
            tk.Radiobutton(h_frame, text=lbl, variable=self._h_var, value=val,
                           font=(FONT, 10), bg=SURFACE, fg=TEXT,
                           selectcolor=CARD, activebackground=SURFACE,
                           activeforeground=TEXT).pack(
                           side="left", padx=12, pady=8)

        # ── font size ────────────────────────────────────────────────────────
        size_row = tk.Frame(body, bg=SURFACE)
        size_row.pack(fill="x", pady=8)
        tk.Label(size_row, text="Font Size:", font=(FONT, 10, "bold"),
                 bg=SURFACE, fg=TEXT).pack(side="left")
        self._size_var = tk.IntVar(value=self._settings.get("font_size", 10))
        tk.Spinbox(size_row, textvariable=self._size_var,
                   from_=6, to=36, width=5,
                   font=(FONT, 10), bg=CARD, fg=TEXT,
                   insertbackground=TEXT, buttonbackground=BORDER,
                   relief="flat", highlightthickness=1,
                   highlightbackground=BORDER).pack(side="left", padx=10, ipady=4)
        tk.Label(size_row, text="pt", font=(FONT, 9),
                 bg=SURFACE, fg=SUBTEXT).pack(side="left")

        # ── start number ─────────────────────────────────────────────────────
        start_row = tk.Frame(body, bg=SURFACE)
        start_row.pack(fill="x", pady=4)
        tk.Label(start_row, text="Start Numbering At:",
                 font=(FONT, 10, "bold"), bg=SURFACE, fg=TEXT).pack(side="left")
        self._start_var = tk.IntVar(value=self._settings.get("start_num", 1))
        tk.Spinbox(start_row, textvariable=self._start_var,
                   from_=0, to=9999, width=6,
                   font=(FONT, 10), bg=CARD, fg=TEXT,
                   insertbackground=TEXT, buttonbackground=BORDER,
                   relief="flat", highlightthickness=1,
                   highlightbackground=BORDER).pack(side="left", padx=10, ipady=4)

        # ── format preview label ─────────────────────────────────────────────
        self._preview_lbl = tk.Label(body,
                                     text=self._preview_text(),
                                     font=(FONT, 9, "italic"),
                                     bg=CARD, fg=ACCENT2,
                                     pady=10, padx=14,
                                     relief="flat", anchor="center")
        self._preview_lbl.pack(fill="x", pady=(14, 0))
        for var in (self._v_var, self._h_var):
            var.trace_add("write", lambda *_: self._preview_lbl.config(
                text=self._preview_text()))

        # ── collect all interactive widgets for enable/disable ────────────────
        self._all_options = [w for w in body.winfo_children()
                              if w is not enable_row]
        self._toggle_state()

        # ── footer ───────────────────────────────────────────────────────────
        foot = tk.Frame(self, bg=SURFACE)
        foot.pack(fill="x", padx=28, pady=16)
        W11Button(foot, text="Cancel", command=self.destroy,
                  bg_color=CARD, fg_color=TEXT,
                  hover_color=BORDER, press_color=BORDER,
                  font_spec=(FONT, 10), padx=14, pady=6
                  ).pack(side="right", padx=6)
        W11Button(foot, text="  Apply  ", command=self._confirm,
                  bg_color=ACCENT, fg_color="#fff",
                  hover_color=ACCENT2, press_color=BORDER,
                  font_spec=(FONT, 10, "bold"), padx=14, pady=6
                  ).pack(side="right")
        W11Button(foot, text="Clear / Off", command=self._clear,
                  bg_color=CARD, fg_color=DANGER,
                  hover_color=BORDER, press_color=BORDER,
                  font_spec=(FONT, 9), padx=10, pady=6
                  ).pack(side="left")

    def _preview_text(self):
        v = self._v_var.get()
        h = self._h_var.get()
        pos_map = {
            ("top",    "left"):   "┌ Top-Left",
            ("top",    "center"): "─ Top-Center ─",
            ("top",    "right"):  "Top-Right ┐",
            ("bottom", "left"):   "└ Bottom-Left",
            ("bottom", "center"): "─ Bottom-Center ─",
            ("bottom", "right"):  "Bottom-Right ┘",
        }
        pos = pos_map.get((v, h), f"{v} {h}")
        return f"Page numbers will appear at:  {pos}"

    def _toggle_state(self):
        state = "normal" if self._enabled_var.get() else "disabled"
        # Re-collect children each time (LabelFrames may have sub-children)
        def _set_state(widget):
            try:
                widget.configure(state=state)
            except tk.TclError:
                pass
            for child in widget.winfo_children():
                _set_state(child)
        for w in self._all_options:
            _set_state(w)

    def _confirm(self):
        self.result = {
            "enabled":   self._enabled_var.get(),
            "v_pos":     self._v_var.get(),
            "h_pos":     self._h_var.get(),
            "font_size": self._size_var.get(),
            "start_num": self._start_var.get(),
        }
        self.destroy()

    def _clear(self):
        self.result = {
            "enabled":   False,
            "v_pos":     "bottom",
            "h_pos":     "center",
            "font_size": 10,
            "start_num": 1,
        }
        self.destroy()


# ── helper: parse "1, 3, 5-8" → set of 0-based indices ───────────────────────
def _parse_page_range(text: str, total: int) -> Optional[set[int]]:
    result = set()
    parts  = re.split(r"[,\s]+", text.strip())
    for part in parts:
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a < 1 or b > total or a > b:
                return None
            result.update(range(a - 1, b))
        elif re.fullmatch(r"\d+", part):
            n = int(part)
            if n < 1 or n > total:
                return None
            result.add(n - 1)
        else:
            return None
    return result or None


# ══════════════════════════════════════════════════════════════════════════════
# Main app
# ══════════════════════════════════════════════════════════════════════════════
class PDFOrganiserApp:
    def __init__(self, root: TkinterDnD.Tk) -> None:
        self.root = root
        self.root.title("PDF Organiser")
        self.root.geometry("1200x780")
        self.root.minsize(960, 640)
        self.root.configure(bg=BG)

        self.pages: list[PageEntry]                        = []
        self._fitz_cache: dict[str, fitz.Document]         = {}
        self._thumb_cache: dict[tuple, ImageTk.PhotoImage] = {}
        self._selected: set[int]                           = set()
        self._preview_img: Optional[ImageTk.PhotoImage]    = None
        self._current_pdf_path: Optional[str]              = None

        # theme
        self._active_theme: str = "Light"

        # virtual-scroll: tracks which cells are currently rendered
        self._scroll_job: Optional[str] = None   # after() id for debounce

        # page-number stamp settings
        self._pagenum_settings: dict = {
            "enabled":   False,
            "v_pos":     "bottom",
            "h_pos":     "center",
            "font_size": 10,
            "start_num": 1,
        }

        # drag state  (press → motion threshold → real drag)
        self._press_idx:  Optional[int]          = None
        self._press_xy:   tuple[int, int]        = (0, 0)
        self._dragging:   bool                   = False
        self._drag_ghost: Optional[tk.Toplevel]  = None
        self._drag_over:  Optional[int]          = None

        self._build_ui()

    # ── UI ─────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # ── Win11 DWM rounded corners + ttk flat style ────────────────────────
        self.root.update_idletasks()
        try:
            _win11_round_corners(self.root.winfo_id())
        except Exception:
            pass
        _apply_ttk_style()

        # ── custom ribbon menu bar (replaces tk.Menu – no OS chrome) ─────────
        self._ribbon = tk.Frame(self.root, bg=SURFACE, pady=0)
        self._ribbon.pack(fill="x", side="top")

        self._ribbon_btns: list[tk.Label] = []

        def _ribbon_item(label, menu_factory):
            """Create a ribbon menu-button that opens a tk.Menu popup."""
            lbl = tk.Label(self._ribbon, text=label,
                           font=(FONT, 9), bg=SURFACE, fg=TEXT,
                           padx=12, pady=7, cursor="hand2")
            lbl.pack(side="left")

            def _enter(_e):
                lbl.configure(bg=CARD)
            def _leave(_e):
                lbl.configure(bg=SURFACE)
            def _click(_e):
                menu = menu_factory()
                lbl.configure(bg=ACCENT)
                try:
                    menu.tk_popup(lbl.winfo_rootx(),
                                  lbl.winfo_rooty() + lbl.winfo_height())
                finally:
                    lbl.configure(bg=SURFACE)

            lbl.bind("<Enter>", _enter)
            lbl.bind("<Leave>", _leave)
            lbl.bind("<Button-1>", _click)
            self._ribbon_btns.append(lbl)
            return lbl

        def _mk_menu():
            return tk.Menu(self.root, tearoff=0,
                           bg=CARD, fg=TEXT, font=(FONT, 9),
                           activebackground=ACCENT, activeforeground="#fff",
                           relief="flat", bd=1,
                           selectcolor=ACCENT)

        def _file_menu_factory():
            m = _mk_menu()
            m.add_command(label="  Open PDF…        Ctrl+O", command=self._open_pdf)
            m.add_command(label="  Insert PDF at Position…", command=self._insert_pdf)
            m.add_separator()
            m.add_command(label="  Save As…          Ctrl+S", command=self._save_as)
            m.add_separator()
            m.add_command(label="  Exit", command=self.root.quit)
            return m

        def _edit_menu_factory():
            m = _mk_menu()
            m.add_command(label="  Select All        Ctrl+A", command=self._select_all)
            m.add_command(label="  Clear Selection",           command=self._clear_all)
            m.add_separator()
            m.add_command(label="  Move Page Up      Alt+↑",  command=self._move_up)
            m.add_command(label="  Move Page Down    Alt+↓",  command=self._move_down)
            m.add_separator()
            m.add_command(label="  Rotate 90°",  command=lambda: self._rotate(90))
            m.add_command(label="  Rotate 180°", command=lambda: self._rotate(180))
            m.add_command(label="  Rotate 270°", command=lambda: self._rotate(270))
            m.add_separator()
            m.add_command(label="  Delete Selected   Del",    command=self._delete_pages)
            m.add_separator()
            m.add_command(label="  Extract Pages…",           command=self._extract_dialog)
            m.add_command(label="  Add Page Numbers…",        command=self._pagenum_dialog)
            m.add_separator()
            sub = _mk_menu()
            for name in THEMES:
                sub.add_command(label=f"  {name}",
                                command=lambda n=name: self._switch_theme(n))
            m.add_cascade(label="  Switch Theme ▸", menu=sub)
            return m

        def _help_menu_factory():
            m = _mk_menu()
            m.add_command(label="  How to Use…",        command=self._show_help)
            m.add_command(label="  Keyboard Shortcuts",  command=self._show_shortcuts)
            return m

        def _about_menu_factory():
            m = _mk_menu()
            m.add_command(label="  About PDF Organiser", command=self._show_about)
            return m

        _ribbon_item("File",  _file_menu_factory)
        _ribbon_item("Edit",  _edit_menu_factory)
        _ribbon_item("Help",  _help_menu_factory)
        _ribbon_item("About", _about_menu_factory)

        # thin accent line under ribbon
        tk.Frame(self.root, bg=ACCENT, height=2).pack(fill="x", side="top")

        # ── keyboard shortcuts ─────────────────────────────────────────────────
        self.root.bind_all("<Control-o>", lambda _e: self._open_pdf())
        self.root.bind_all("<Control-s>", lambda _e: self._save_as())
        self.root.bind_all("<Control-a>", lambda _e: self._select_all())
        self.root.bind_all("<Delete>",    lambda _e: self._delete_pages())
        self.root.bind_all("<Alt-Up>",    lambda _e: self._move_up())
        self.root.bind_all("<Alt-Down>",  lambda _e: self._move_down())

        # ── top bar ───────────────────────────────────────────────────────────
        self._top = tk.Frame(self.root, bg=SURFACE, pady=10)
        self._top.pack(fill="x")
        self._title_lbl = tk.Label(self._top, text="PDF  ORGANISER",
                                   font=(FONT, 16, "bold"),
                                   bg=SURFACE, fg=ACCENT)
        self._title_lbl.pack(side="left", padx=20)

        # Theme menu button
        self._theme_var = tk.StringVar(value=self._active_theme)
        theme_mb = tk.Menubutton(
            self._top, textvariable=self._theme_var,
            font=(FONT, 9, "bold"), bg=CARD, fg=SUBTEXT,
            activebackground=BORDER, activeforeground=TEXT,
            relief="flat", cursor="hand2", padx=10, pady=5,
            indicatoron=False)
        theme_mb.pack(side="left", padx=6, pady=4)
        theme_menu = tk.Menu(theme_mb, tearoff=0,
                             bg=CARD, fg=TEXT,
                             activebackground=ACCENT, activeforeground="#fff",
                             font=(FONT, 9), relief="flat")
        for name in THEMES:
            theme_menu.add_command(label=name,
                                   command=lambda n=name: self._switch_theme(n))
        theme_mb["menu"] = theme_menu
        self._theme_mb = theme_mb

        for txt, cmd, bg, fg in [
            ("Open PDF",     self._open_pdf,   ACCENT,  "#fff"),
            ("Insert PDF +", self._insert_pdf, CARD,    ACCENT2),
            ("Save As\u2026",     self._save_as,    SUCCESS, BG),
        ]:
            self._btn(self._top, txt, cmd, bg, fg).pack(side="right", padx=8, pady=4)

        # ── status bar ────────────────────────────────────────────────────────
        self.status_var = tk.StringVar(
            value="Open a PDF  \u00b7  drag thumbnails to reorder  \u00b7  right-click for options")
        self._status_bar = tk.Label(self.root, textvariable=self.status_var,
                                    font=(FONT, 9), bg=BORDER, fg=SUBTEXT,
                                    anchor="w", padx=14)
        self._status_bar.pack(fill="x", side="bottom", ipady=4)

        # progress (hidden)
        self.progress = ttk.Progressbar(self.root, orient="horizontal",
                                        mode="determinate", length=300,
                                        style="W11.Horizontal.TProgressbar")

        # ── main pane: PanedWindow for resizable preview ──────────────────────
        self._paned = tk.PanedWindow(self.root, orient="horizontal",
                                     bg=BG, sashwidth=7,
                                     sashrelief="flat", sashpad=2,
                                     handlesize=0)
        self._paned.pack(fill="both", expand=True)

        # ── left panel ───────────────────────────────────────────────────────
        left = tk.Frame(self._paned, bg=BG)
        self._paned.add(left, stretch="always", minsize=300)

        # toolbar  row 1
        self._tb1 = tk.Frame(left, bg=SURFACE, pady=5)
        self._tb1.pack(fill="x")
        for txt, cmd, bg, fg in [
            ("\u2191 Up",        self._move_up,            SURFACE, TEXT),
            ("\u2193 Down",      self._move_down,           SURFACE, TEXT),
            ("\u21bb 90\u00b0",       lambda: self._rotate(90),  SURFACE, WARNING),
            ("\u21bb 180\u00b0",      lambda: self._rotate(180), SURFACE, WARNING),
            ("\u21bb 270\u00b0",      lambda: self._rotate(270), SURFACE, WARNING),
            ("\u2715 Delete",    self._delete_pages,        SURFACE, DANGER),
        ]:
            self._btn(self._tb1, txt, cmd, bg, fg, pad=6, width=9).pack(
                side="left", padx=4, pady=3)

        # toolbar  row 2
        self._tb2 = tk.Frame(left, bg=SURFACE, pady=5)
        self._tb2.pack(fill="x")
        for txt, cmd, bg, fg in [
            ("\u29c9 Extract",      self._extract_dialog,      SURFACE, ACCENT2),
            ("# Page Nums",    self._pagenum_dialog,       SURFACE, SUCCESS),
            ("Select All",     self._select_all,           SURFACE, SUBTEXT),
            ("\u2298 Clear All",    self._clear_all,            SURFACE, DANGER),
        ]:
            self._btn(self._tb2, txt, cmd, bg, fg, pad=6, width=11).pack(
                side="left", padx=4, pady=3)

        self.count_var = tk.StringVar(value="")
        tk.Label(self._tb2, textvariable=self.count_var,
                 font=(FONT, 9), bg=SURFACE, fg=SUBTEXT).pack(
                 side="right", padx=12)

        # scroll canvas
        sf = tk.Frame(left, bg=BG)
        sf.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(sf, bg=BG, highlightthickness=0)
        vbar = ttk.Scrollbar(sf, orient="vertical", command=self.canvas.yview)
        self._vbar = vbar

        def _yscroll_cmd(*args):
            vbar.set(*args)
            self._schedule_virtual_render()

        self.canvas.configure(yscrollcommand=_yscroll_cmd)
        vbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.thumb_frame = tk.Frame(self.canvas, bg=BG)
        self._cw = self.canvas.create_window(
            (0, 0), window=self.thumb_frame, anchor="nw")
        self.thumb_frame.bind("<Configure>", self._on_thumb_frame_configure)
        self.canvas.bind("<Configure>", lambda e: (
            self.canvas.itemconfig(self._cw, width=e.width),
            self._schedule_virtual_render()))

        self.canvas.drop_target_register(DND_FILES)
        self.canvas.dnd_bind("<<Drop>>", self._on_file_drop)

        # Safety net: catch mouse release anywhere on the window.
        self.root.bind("<ButtonRelease-1>", self._on_root_release, add="+")

        # ── right panel: preview (resizable via sash) ─────────────────────────
        self._right = tk.Frame(self._paned, bg=SURFACE)
        self._paned.add(self._right, stretch="never", minsize=180,
                        width=PREV_W + 30)
        self._prev_title = tk.Label(self._right, text="PAGE PREVIEW",
                                    font=(FONT, 9, "bold"),
                                    bg=SURFACE, fg=SUBTEXT, pady=8)
        self._prev_title.pack()
        self.prev_lbl = tk.Label(self._right, bg=CARD)
        self.prev_lbl.pack(padx=12, pady=(0, 8))
        self.prev_info = tk.Label(self._right, text="Click a page to preview",
                                  font=(FONT, 9), bg=SURFACE, fg=SUBTEXT,
                                  wraplength=PREV_W - 10)
        self.prev_info.pack(padx=12)
        rot_row = tk.Frame(self._right, bg=SURFACE)
        rot_row.pack(pady=8)
        for lbl, deg in [("\u21ba \u221290\u00b0", -90), ("\u21bb +90\u00b0", 90), ("\u21bb 180\u00b0", 180)]:
            self._btn(rot_row, lbl, lambda d=deg: self._rotate(d),
                      CARD, WARNING, pad=6, width=8).pack(side="left", padx=4)

    # ── canvas configure callback ────────────────────────────────────────────

    def _on_thumb_frame_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self._schedule_virtual_render()

    # ── virtual scroll: only render thumbnails near the visible viewport ───────

    def _schedule_virtual_render(self, delay_ms: int = 80):
        """Debounce virtual rendering so it fires once after scrolling stops."""
        if self._scroll_job:
            self.root.after_cancel(self._scroll_job)
        self._scroll_job = self.root.after(delay_ms, self._virtual_render)

    def _virtual_render(self):
        """Render thumbnail images only for cells visible (± buffer) in canvas."""
        self._scroll_job = None
        if not self.pages:
            return
        # Determine visible y range in canvas (content) coordinates
        try:
            top_frac, bot_frac = self.canvas.yview()
        except Exception:
            return
        content_h = self.thumb_frame.winfo_height()
        if content_h <= 1:
            return
        vis_top = top_frac * content_h - VIRTUAL_SCROLL_BUFFER
        vis_bot = bot_frac * content_h + VIRTUAL_SCROLL_BUFFER

        for cell in self.thumb_frame.winfo_children():
            # Find the img_lbl child and check if the cell is in viewport
            try:
                cy = cell.winfo_y()
                ch = cell.winfo_height()
            except Exception:
                continue
            in_view = (cy + ch >= vis_top) and (cy <= vis_bot)
            # Find img_lbl (first Label child)
            for child in cell.winfo_children():
                if isinstance(child, tk.Label) and hasattr(child, "_lazy_entry"):
                    if in_view and not child._loaded:
                        entry = child._lazy_entry
                        img = self._thumbnail(entry)
                        child.configure(image=img)
                        child.image = img
                        child._loaded = True
                    break

    # ── theme switching ───────────────────────────────────────────────────────

    def _switch_theme(self, name: str):
        _apply_theme(name)
        self._active_theme = name
        self._theme_var.set(name)
        self._thumb_cache.clear()    # thumbnails use THUMB_BG, must regenerate
        self._placeholder_img = None     # rebuild placeholder with new THUMB_BG
        self._recolour_ui()
        self._redraw()

    def _recolour_ui(self):
        """Re-apply colour variables to all major static widgets."""
        self.root.configure(bg=BG)
        # ribbon bar
        self._ribbon.configure(bg=SURFACE)
        for lbl in self._ribbon_btns:
            lbl.configure(bg=SURFACE, fg=TEXT)
        # top bar
        self._top.configure(bg=SURFACE)
        self._title_lbl.configure(bg=SURFACE, fg=ACCENT)
        self._theme_mb.configure(bg=CARD, fg=SUBTEXT,
                                 activebackground=BORDER, activeforeground=TEXT)
        for w in self._top.winfo_children():
            if isinstance(w, W11Button):
                w.update_parent_bg(SURFACE)
        # toolbars
        for frame in (self._tb1, self._tb2):
            frame.configure(bg=SURFACE)
            for w in frame.winfo_children():
                try:
                    if isinstance(w, W11Button):
                        w.update_parent_bg(SURFACE)
                    else:
                        w.configure(bg=SURFACE, fg=TEXT)
                except Exception:
                    pass
        # canvas area
        self.canvas.configure(bg=BG)
        self.thumb_frame.configure(bg=BG)
        # status bar
        self._status_bar.configure(bg=BORDER, fg=SUBTEXT)
        # preview panel
        self._right.configure(bg=SURFACE)
        self._prev_title.configure(bg=SURFACE, fg=SUBTEXT)
        self.prev_lbl.configure(bg=CARD)
        self.prev_info.configure(bg=SURFACE, fg=SUBTEXT)
        # paned sash colour
        self._paned.configure(bg=BG)

    # ── menu dialog helpers ───────────────────────────────────────────────────

    def _show_about(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("About PDF Organiser")
        dlg.configure(bg=SURFACE)
        dlg.resizable(False, False)
        dlg.geometry("420x280")
        dlg.grab_set()
        tk.Label(dlg, text="PDF  ORGANISER",
                 font=(FONT, 20, "bold"), bg=SURFACE, fg=ACCENT,
                 pady=18).pack()
        tk.Label(dlg, text="Version 6  \u00b7  Modern UI",
                 font=(FONT, 10), bg=SURFACE, fg=SUBTEXT).pack()
        tk.Frame(dlg, bg=BORDER, height=1).pack(fill="x", padx=30, pady=14)
        tk.Label(dlg, text="Developed for Personal use only",
                 font=(FONT, 10, "bold"), bg=SURFACE, fg=TEXT).pack()
        tk.Label(dlg, text="Built with Python \u00b7 Tkinter \u00b7 PyMuPDF \u00b7 pypdf",
                 font=(FONT, 9), bg=SURFACE, fg=SUBTEXT, pady=6).pack()
        tk.Label(dlg, text="Supports: Open \u00b7 Reorder \u00b7 Rotate \u00b7 Extract \u00b7 Insert \u00b7 Save",
                 font=(FONT, 9), bg=SURFACE, fg=SUBTEXT).pack()
        tk.Frame(dlg, bg=BORDER, height=1).pack(fill="x", padx=30, pady=14)
        W11Button(dlg, text="Close", command=dlg.destroy,
                  bg_color=ACCENT, fg_color="#fff",
                  hover_color=ACCENT2, press_color=BORDER,
                  font_spec=(FONT, 10, "bold"), padx=20, pady=6).pack(pady=4)

    def _show_help(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("How to Use \u2013 PDF Organiser")
        dlg.configure(bg=SURFACE)
        dlg.resizable(False, False)
        dlg.geometry("500x420")
        dlg.grab_set()
        tk.Label(dlg, text="How to Use", font=(FONT, 15, "bold"),
                 bg=SURFACE, fg=ACCENT, pady=14).pack()
        help_text = (
            "1.  Open a PDF via File \u2192 Open PDF  or drag-and-drop onto the thumbnail area.\n\n"
            "2.  Click a thumbnail to select it (Ctrl+click or Shift+click for multi-select).\n\n"
            "3.  Drag thumbnails to reorder pages  (5-pixel threshold keeps clicks clean).\n\n"
            "4.  Use the toolbar or right-click menu to:\n"
            "      \u2022 Move pages Up / Down\n"
            "      \u2022 Rotate 90\u00b0 / 180\u00b0 / 270\u00b0\n"
            "      \u2022 Delete selected pages\n"
            "      \u2022 Extract pages to a new PDF\n\n"
            "5.  Insert another PDF at any position via File \u2192 Insert PDF.\n\n"
            "6.  Add page numbers via Edit \u2192 Add Page Numbers.\n\n"
            "7.  Save the result via File \u2192 Save As  (Ctrl+S).\n\n"
            "8.  Switch colour themes via Edit \u2192 Switch Theme."
        )
        txt = tk.Text(dlg, font=(FONT, 9), bg=CARD, fg=TEXT,
                      relief="flat", padx=16, pady=12, wrap="word",
                      highlightthickness=0, bd=0)
        txt.insert("1.0", help_text)
        txt.configure(state="disabled")
        txt.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        W11Button(dlg, text="Close", command=dlg.destroy,
                  bg_color=ACCENT, fg_color="#fff",
                  hover_color=ACCENT2, press_color=BORDER,
                  font_spec=(FONT, 10, "bold"), padx=20, pady=6).pack(pady=8)

    def _show_shortcuts(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Keyboard Shortcuts")
        dlg.configure(bg=SURFACE)
        dlg.resizable(False, False)
        dlg.geometry("380x320")
        dlg.grab_set()
        tk.Label(dlg, text="Keyboard Shortcuts", font=(FONT, 13, "bold"),
                 bg=SURFACE, fg=ACCENT, pady=12).pack()
        shortcuts = [
            ("Ctrl + O",    "Open PDF"),
            ("Ctrl + S",    "Save As"),
            ("Ctrl + A",    "Select All"),
            ("Delete",      "Delete selected pages"),
            ("Alt + \u2191", "Move page up"),
            ("Alt + \u2193", "Move page down"),
            ("Ctrl+Click",  "Multi-select"),
            ("Shift+Click", "Range select"),
            ("Right-click", "Context menu"),
        ]
        tbl = tk.Frame(dlg, bg=SURFACE)
        tbl.pack(padx=28, pady=4, fill="x")
        for i, (key, desc) in enumerate(shortcuts):
            row_bg = CARD if i % 2 == 0 else SURFACE
            row = tk.Frame(tbl, bg=row_bg)
            row.pack(fill="x")
            tk.Label(row, text=key, font=(FONT, 9, "bold"), width=14,
                     bg=row_bg, fg=ACCENT, anchor="w",
                     padx=10, pady=5).pack(side="left")
            tk.Label(row, text=desc, font=(FONT, 9),
                     bg=row_bg, fg=TEXT, anchor="w",
                     padx=6, pady=5).pack(side="left")
        W11Button(dlg, text="Close", command=dlg.destroy,
                  bg_color=ACCENT, fg_color="#fff",
                  hover_color=ACCENT2, press_color=BORDER,
                  font_spec=(FONT, 10, "bold"), padx=20, pady=6).pack(pady=14)

    def _btn(self, parent, text, command, bg, fg, pad=8, width=None):
        return W11Button(parent, text=text, command=command,
                         bg_color=bg, fg_color=fg,
                         hover_color=ACCENT, press_color=ACCENT2,
                         font_spec=(FONT, 9, "bold"),
                         padx=pad, pady=4,
                         width=width)

    # ── PDF loading ───────────────────────────────────────────────────────────

    def _open_pdf(self):
        path = filedialog.askopenfilename(
            title="Open PDF", filetypes=[("PDF Files", "*.pdf")])
        if path:
            self._load_pdf(path, replace=True)

    def _on_file_drop(self, event):
        for f in self.root.tk.splitlist(event.data):
            if f.lower().endswith(".pdf"):
                self._load_pdf(f, replace=not self.pages)
                break

    def _load_pdf(self, path: str, replace: bool = True):
        if replace:
            self.pages.clear()
            self._thumb_cache.clear()
            self._current_pdf_path = path
        try:
            reader = PdfReader(path)
            for i, pg in enumerate(reader.pages):
                rot = int(pg.get("/Rotate", 0) or 0)
                self.pages.append(PageEntry(path, i, rot))
        except Exception as e:
            messagebox.showerror("Error", f"Cannot open PDF:\n{e}")
            return
        self._get_fitz(path)
        self._redraw()
        self._status(f"Opened: {os.path.basename(path)}  ({len(self.pages)} pages)"
                     "  ·  drag to reorder  ·  right-click for options")

    def _get_fitz(self, path: str) -> fitz.Document:
        if path not in self._fitz_cache:
            self._fitz_cache[path] = fitz.open(path)
        return self._fitz_cache[path]

    # ── thumbnail grid ────────────────────────────────────────────────────────

    def _cols(self):
        return max(1, (self.canvas.winfo_width() or 700) // (THUMB_W + 28))

    def _redraw(self):
        for w in self.thumb_frame.winfo_children():
            w.destroy()
        cols = self._cols()
        for idx, entry in enumerate(self.pages):
            r, c = divmod(idx, cols)
            self._make_cell(idx, entry, r, c)
        self._update_count()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        # After layout settles, render only the visible cells
        self.root.after(50, self._virtual_render)

    def _make_cell(self, idx: int, entry: PageEntry, row: int, col: int):
        is_sel  = idx in self._selected
        is_over = self._dragging and idx == self._drag_over
        outer   = DRAG_HL if is_over else (ACCENT if is_sel else BG)

        cell = tk.Frame(self.thumb_frame, bg=outer, padx=6, pady=6,
                        highlightthickness=1,
                        highlightbackground=BORDER if not is_sel and not is_over else outer)
        cell.grid(row=row, column=col, padx=5, pady=5)

        img = self._thumbnail(entry)
        img_lbl = tk.Label(cell, image=img, bg=outer, bd=0,
                           relief="flat", cursor="hand2")
        img_lbl.image = img
        img_lbl.pack()

        pg_lbl = tk.Label(cell,
                          text=f"p{entry.page_index + 1}"
                               + (f" ↻{entry.rotation}°" if entry.rotation else ""),
                          font=(FONT, 7), bg=outer,
                          fg=ACCENT2 if is_sel else SUBTEXT)
        pg_lbl.pack(pady=(2, 0))

        for w in (cell, img_lbl, pg_lbl):
            w.bind("<ButtonPress-1>",   lambda e, i=idx: self._on_press(i, e))
            w.bind("<B1-Motion>",       self._on_b1_motion)
            w.bind("<ButtonRelease-1>", self._on_release)
            w.bind("<Button-3>",        lambda e, i=idx: self._right_click(i, e))

    def _thumbnail(self, entry: PageEntry) -> ImageTk.PhotoImage:
        key = (entry.source_path, entry.page_index, entry.rotation)
        if key in self._thumb_cache:
            return self._thumb_cache[key]
        doc  = self._get_fitz(entry.source_path)
        page = doc.load_page(entry.page_index)
        mat  = fitz.Matrix(0.22, 0.22).prerotate(entry.rotation)
        pix  = page.get_pixmap(matrix=mat, alpha=False)
        img  = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        img.thumbnail((THUMB_W, THUMB_H), Image.LANCZOS)
        bg = Image.new("RGB", (THUMB_W, THUMB_H), THUMB_BG)
        bg.paste(img, ((THUMB_W - img.width) // 2, (THUMB_H - img.height) // 2))
        tk_img = ImageTk.PhotoImage(bg)
        self._thumb_cache[key] = tk_img
        return tk_img

    # ── press / drag / release  (threshold-based) ─────────────────────────────

    def _on_press(self, idx: int, event):
        """Record press position; wait to see if it becomes a drag."""
        self._press_idx = idx
        self._press_xy  = (event.x_root, event.y_root)
        self._dragging  = False

    def _on_b1_motion(self, event):
        if self._press_idx is None:
            return

        dx = abs(event.x_root - self._press_xy[0])
        dy = abs(event.y_root - self._press_xy[1])

        if not self._dragging:
            if dx < DRAG_THR and dy < DRAG_THR:
                return                          # still within click threshold
            # threshold crossed → begin drag
            self._dragging = True
            self._start_ghost(self._press_idx, event)

        # move ghost
        if self._drag_ghost:
            self._drag_ghost.geometry(
                f"+{event.x_root + 14}+{event.y_root + 14}")

        # highlight drop target
        target = self._idx_at(event.x_root, event.y_root)
        if target != self._drag_over:
            self._drag_over = target
            self._redraw()

    def _on_release(self, event):
        if self._dragging:
            # ── finish drag ──────────────────────────────────────────────────
            if self._drag_ghost:
                try:
                    self._drag_ghost.destroy()
                except Exception:
                    pass
                self._drag_ghost = None

            src = self._press_idx
            dst = self._drag_over
            self._dragging  = False
            self._drag_over = None
            self._press_idx = None

            if src is not None and dst is not None and src != dst:
                page = self.pages.pop(src)
                self.pages.insert(dst, page)
                self._selected = {dst if i == src else i for i in self._selected}
                self._status(f"Moved page {page.page_index + 1} → position {dst + 1}")
            self._redraw()
        else:
            # ── it was a plain click ─────────────────────────────────────────
            idx = self._press_idx
            self._press_idx = None
            if idx is None:
                return
            if event.state & 0x0001 or event.state & 0x0004:   # Shift / Ctrl
                self._selected ^= {idx}
            else:
                self._selected = {idx}
            self._redraw()
            self._show_preview(idx)

    def _start_ghost(self, idx: int, event):
        # destroy any previously lingering ghost before creating a new one
        if self._drag_ghost:
            try:
                self._drag_ghost.destroy()
            except Exception:
                pass
            self._drag_ghost = None

        ghost = tk.Toplevel(self.root)
        ghost.overrideredirect(True)
        ghost.attributes("-alpha", 0.75)
        ghost.attributes("-topmost", True)
        img = self._thumbnail(self.pages[idx])
        lbl = tk.Label(ghost, image=img, bg=DRAG_HL, bd=3, relief="flat")
        lbl.image = img
        lbl.pack()
        self._drag_ghost = ghost
        ghost.geometry(f"+{event.x_root + 14}+{event.y_root + 14}")

    def _idx_at(self, x_root: int, y_root: int) -> Optional[int]:
        widget = self.root.winfo_containing(x_root, y_root)
        if widget is None:
            return None
        children = list(self.thumb_frame.winfo_children())
        w = widget
        for _ in range(4):
            if w in children:
                return children.index(w)
            try:
                w = w.master
            except Exception:
                break
        return None

    def _on_root_release(self, event):
        """Fallback: destroy any stuck ghost if the mouse is released anywhere."""
        if self._drag_ghost:
            try:
                self._drag_ghost.destroy()
            except Exception:
                pass
            self._drag_ghost = None
        if self._dragging:
            self._dragging  = False
            self._drag_over = None
            self._press_idx = None
            self._redraw()

    # ── selection helpers ─────────────────────────────────────────────────────

    def _select_all(self):
        self._selected = set(range(len(self.pages)))
        self._redraw()

    def _clear_all(self):
        if not self.pages:
            return
        if not messagebox.askyesno("Clear All",
                                   "Remove all pages and close the current PDF?"):
            return
        self.pages.clear()
        self._selected.clear()
        self._thumb_cache.clear()
        self._fitz_cache.clear()
        self._current_pdf_path = None
        self._redraw()
        self.prev_lbl.config(image="")
        self.prev_info.config(text="Click a page to preview")
        self._status("Cleared  ·  open a PDF to begin")

    def _update_count(self):
        n, s = len(self.pages), len(self._selected)
        txt = f"{n} page{'s' if n != 1 else ''}"
        if s:
            txt += f"  ·  {s} selected"
        self.count_var.set(txt)

    # ── right-click context menu ──────────────────────────────────────────────

    def _right_click(self, idx: int, event):
        # cancel any pending drag that might have started
        self._press_idx = None
        self._dragging  = False
        if self._drag_ghost:
            self._drag_ghost.destroy()
            self._drag_ghost = None

        if idx not in self._selected:
            self._selected = {idx}
            self._redraw()
        self._show_preview(idx)

        n     = len(self._selected)
        label = f"page {idx + 1}" if n == 1 else f"{n} pages"

        menu = tk.Menu(self.root, tearoff=0,
                       bg=CARD, fg=TEXT,
                       activebackground=ACCENT, activeforeground="#fff",
                       font=(FONT, 10), relief="flat", bd=0)

        menu.add_command(label=f"\U0001f441  Preview  page {idx + 1}",
                         command=lambda: self._show_preview(idx))
        menu.add_separator()
        menu.add_command(label=f"↑  Move Up  ({label})",
                         command=self._move_up)
        menu.add_command(label=f"↓  Move Down  ({label})",
                         command=self._move_down)
        menu.add_separator()
        menu.add_command(label=f"↻  Rotate +90°  ({label})",
                         command=lambda: self._rotate(90))
        menu.add_command(label=f"↻  Rotate +180°  ({label})",
                         command=lambda: self._rotate(180))
        menu.add_command(label=f"↺  Rotate −90°  ({label})",
                         command=lambda: self._rotate(-90))
        menu.add_separator()
        menu.add_command(label=f"⧉  Extract  ({label})",
                         command=self._extract_dialog)
        menu.add_separator()
        menu.add_command(label=f"✕  Delete  ({label})",
                         foreground=DANGER,
                         command=self._delete_pages)

        menu.tk_popup(event.x_root, event.y_root)

    # ── preview panel ─────────────────────────────────────────────────────────

    def _show_preview(self, idx: int):
        if idx >= len(self.pages):
            return
        entry = self.pages[idx]
        doc   = self._get_fitz(entry.source_path)
        page  = doc.load_page(entry.page_index)
        # Use actual current panel width for fluid scaling after sash resize
        panel_w = max(180, self._right.winfo_width() - 30)
        panel_h = max(200, self._right.winfo_height() - 120)
        scale = min(panel_w / page.rect.width, panel_h / page.rect.height)
        mat   = fitz.Matrix(scale, scale).prerotate(entry.rotation)
        pix   = page.get_pixmap(matrix=mat, alpha=False)
        img   = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        self._preview_img = ImageTk.PhotoImage(img)
        self.prev_lbl.config(image=self._preview_img,
                             width=pix.width, height=pix.height)
        self.prev_info.config(
            text=f"Page {entry.page_index + 1}  ·  "
                 f"{int(page.rect.width)}×{int(page.rect.height)} pt"
                 + (f"  ·  {entry.rotation}° rotation" if entry.rotation else ""))

    # ── page operations ───────────────────────────────────────────────────────

    def _sel_sorted(self):
        return sorted(self._selected)

    def _move_up(self):
        idxs = self._sel_sorted()
        if not idxs or idxs[0] == 0:
            return
        for i in idxs:
            self.pages[i - 1], self.pages[i] = self.pages[i], self.pages[i - 1]
        self._selected = {i - 1 for i in self._selected}
        self._redraw()

    def _move_down(self):
        idxs = self._sel_sorted()[::-1]
        if not idxs or idxs[0] >= len(self.pages) - 1:
            return
        for i in idxs:
            self.pages[i], self.pages[i + 1] = self.pages[i + 1], self.pages[i]
        self._selected = {i + 1 for i in self._selected}
        self._redraw()

    def _rotate(self, degrees: int):
        if not self._selected:
            messagebox.showinfo("Rotate", "Select one or more pages first.")
            return
        for i in self._selected:
            self.pages[i].rotation = (self.pages[i].rotation + degrees) % 360
        for i in self._selected:
            e = self.pages[i]
            for k in [k for k in self._thumb_cache
                      if k[0] == e.source_path and k[1] == e.page_index]:
                del self._thumb_cache[k]
        self._redraw()
        if self._selected:
            self._show_preview(next(iter(self._selected)))

    def _delete_pages(self):
        if not self._selected:
            messagebox.showinfo("Delete", "Select one or more pages first.")
            return
        if len(self._selected) == len(self.pages):
            messagebox.showerror("Delete", "Cannot delete all pages.")
            return
        n = len(self._selected)
        for i in sorted(self._selected, reverse=True):
            self.pages.pop(i)
        self._selected.clear()
        self._redraw()
        self.prev_lbl.config(image="")
        self.prev_info.config(text="Click a page to preview")
        self._status(f"Deleted {n} page(s)")

    # ── extract dialog ────────────────────────────────────────────────────────

    def _extract_dialog(self):
        if not self.pages:
            messagebox.showinfo("Extract", "Open a PDF first.")
            return
        dlg = ExtractDialog(self.root, self.pages,
                            self._fitz_cache, self._thumb_cache,
                            self._selected)
        if dlg.result is None:
            return
        out = filedialog.asksaveasfilename(
            title="Save Extracted Pages As",
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")])
        if not out:
            return
        writer = PdfWriter()
        for i in dlg.result:
            e  = self.pages[i]
            pg = PdfReader(e.source_path).pages[e.page_index]
            if e.rotation:
                pg.rotate(e.rotation)
            writer.add_page(pg)
        try:
            with open(out, "wb") as f:
                writer.write(f)
            self._status(
                f"✓  Extracted {len(dlg.result)} pages → {os.path.basename(out)}")
            messagebox.showinfo("Done",
                                f"Saved {len(dlg.result)} page(s) to:\n{out}")
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    # ── insert PDF ────────────────────────────────────────────────────────────

    def _insert_pdf(self):
        if not self.pages:
            messagebox.showinfo("Insert", "Open a PDF first.")
            return
        path = filedialog.askopenfilename(
            title="Select PDF to Insert",
            filetypes=[("PDF Files", "*.pdf")])
        if not path:
            return
        ans = simpledialog.askinteger(
            "Insert Position",
            f"Insert before which page?  (1 – {len(self.pages) + 1})",
            minvalue=1, maxvalue=len(self.pages) + 1,
            parent=self.root)
        if ans is None:
            return
        try:
            reader = PdfReader(path)
        except Exception as e:
            messagebox.showerror("Error", f"Cannot open PDF:\n{e}")
            return
        new = [PageEntry(path, i) for i in range(len(reader.pages))]
        self.pages[ans - 1:ans - 1] = new
        self._get_fitz(path)
        self._redraw()
        self._status(f"Inserted {len(new)} pages from "
                     f"{os.path.basename(path)} at position {ans}")

    # ── page number dialog ────────────────────────────────────────────────────

    def _pagenum_dialog(self):
        if not self.pages:
            messagebox.showinfo("Page Numbers", "Open a PDF first.")
            return
        dlg = PageNumberDialog(self.root, self._pagenum_settings)
        if dlg.result is not None:
            self._pagenum_settings = dlg.result
            if dlg.result["enabled"]:
                v = dlg.result["v_pos"].capitalize()
                h = dlg.result["h_pos"].capitalize()
                self._status(
                    f"✓  Page numbers ON  ·  {v}-{h}  ·  "
                    f"size {dlg.result['font_size']}pt  ·  "
                    f"starting at {dlg.result['start_num']}  "
                    f"(applied on Save)")
            else:
                self._status("Page numbers OFF")

    # ── save ──────────────────────────────────────────────────────────────────

    def _save_as(self):
        if not self.pages:
            messagebox.showinfo("Save", "Nothing to save.")
            return
        default = ""
        if self._current_pdf_path:
            base    = os.path.splitext(os.path.basename(self._current_pdf_path))[0]
            default = base + "_organised.pdf"
        out = filedialog.asksaveasfilename(
            title="Save As", initialfile=default,
            defaultextension=".pdf",
            filetypes=[("PDF Files", "*.pdf")])
        if not out:
            return
        self.progress["value"] = 0
        self.progress.pack(pady=(0, 2))
        self._status("Saving…")
        threading.Thread(target=self._do_save, args=(out,), daemon=True).start()

    def _do_save(self, out: str):
        writer = PdfWriter()
        total  = len(self.pages)
        try:
            for i, e in enumerate(self.pages):
                pg = PdfReader(e.source_path).pages[e.page_index]
                if e.rotation:
                    pg.rotate(e.rotation)
                writer.add_page(pg)
                pct = int((i + 1) / total * 80)
                self.root.after(0, lambda v=pct: self.progress.configure(value=v))

            # ── write base PDF ────────────────────────────────────────────────
            import io, tempfile
            tmp_path = out + ".tmp_base.pdf"
            with open(tmp_path, "wb") as f:
                writer.write(f)

            # ── optionally stamp page numbers ─────────────────────────────────
            cfg = self._pagenum_settings
            if cfg.get("enabled"):
                self._stamp_page_numbers(tmp_path, out, cfg, total)
                os.remove(tmp_path)
            else:
                os.replace(tmp_path, out)

            self.root.after(0, lambda: self.progress.configure(value=100))
            self.root.after(300, lambda: self._save_done(out, total))
        except Exception as exc:
            # clean up temp file if it exists
            tmp = out + ".tmp_base.pdf"
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
            self.root.after(0, lambda e=exc: self._save_err(str(e)))

    def _stamp_page_numbers(self, src: str, dst: str, cfg: dict, total: int):
        """Overlay page numbers on every page using fitz (PyMuPDF)."""
        doc = fitz.open(src)
        font_size = cfg["font_size"]
        v_pos     = cfg["v_pos"]    # "top" | "bottom"
        h_pos     = cfg["h_pos"]    # "left" | "center" | "right"
        start_num = cfg["start_num"]
        margin    = font_size * 1.8  # distance from page edge

        for i, page in enumerate(doc):
            number = start_num + i
            text   = str(number)
            w, h   = page.rect.width, page.rect.height

            # vertical Y
            if v_pos == "top":
                y = margin
            else:
                y = h - margin

            # measure text width for alignment
            text_w = fitz.get_text_length(text, fontname="helv", fontsize=font_size)

            # horizontal X
            if h_pos == "left":
                x = margin
            elif h_pos == "right":
                x = w - margin - text_w
            else:  # center
                x = (w - text_w) / 2

            point = fitz.Point(x, y)
            page.insert_text(
                point, text,
                fontname="helv",
                fontsize=font_size,
                color=(0.2, 0.2, 0.2),
            )
            pct = 80 + int((i + 1) / total * 18)
            self.root.after(0, lambda v=pct: self.progress.configure(value=v))

        doc.save(dst, garbage=4, deflate=True)
        doc.close()


    def _save_done(self, out: str, total: int):
        self.progress.pack_forget()
        self._status(f"✓  Saved {total} pages → {os.path.basename(out)}")
        messagebox.showinfo("Saved", f"PDF saved successfully:\n{out}")

    def _save_err(self, msg: str):
        self.progress.pack_forget()
        self._status("✗  Save failed")
        messagebox.showerror("Save Failed", msg)

    def _status(self, msg: str):
        self.status_var.set(f"  {msg}")


# ── entry point ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # ── Windows taskbar icon fix ───────────────────────────────────────────────
    # Setting a unique AppUserModelID tells Windows to treat this as its own
    # app rather than grouping it under the Python launcher, so the taskbar
    # picks up the window icon instead of showing the Python logo.
    if platform.system() == "Windows":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "AlMasaood.PDFOrganiser.1.0"
            )
        except Exception:
            pass

    root = TkinterDnD.Tk()

    # Apply the .ico to both the title-bar and the taskbar button.
    # default= covers every Toplevel window that opens later too.
    _icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
    if os.path.isfile(_icon_path):
        try:
            root.iconbitmap(default=_icon_path)
        except Exception:
            pass

    PDFOrganiserApp(root)
    root.mainloop()
