"""Grid curator for the demo playlist.

A simple point-and-click window to choose which dataset images the demo shows.
Click a thumbnail to toggle it: a GREEN border means it plays in the demo
(show=1); a dimmed RED one means it is hidden (show=0). Nothing is ever
deleted - hiding only flips the `show` column in runs/demo_playlist.csv.

    ./curate.sh                 # from the repo root
    ./curate.sh --cols 8        # more columns
    python curate.py --playlist runs/demo_playlist.csv

Build the playlist first with:  ./demo.sh --scan
"""

import argparse
import csv
import os
import tkinter as tk
from tkinter import messagebox, ttk

from PIL import Image, ImageEnhance, ImageTk

GREEN = "#2fae3c"
RED = "#c8322d"
BG = "#1e1e1e"
FG = "#eaeaea"
STATE_FG = {"ok": "#53d16a", "warn": "#e6c21e", "alert": "#ff6b66", "off": "#888888"}


def truthy(v):
    return str(v).strip().lower() in ("1", "true", "yes")


class Curator:
    def __init__(self, root, playlist, cols, thumb_w):
        self.root = root
        self.playlist = playlist
        self.cols = cols
        self.thumb_w = thumb_w
        self.dirty = False

        with open(playlist, newline="") as f:
            r = csv.DictReader(f)
            self.fields = r.fieldnames
            self.rows = list(r)
        if "show" not in (self.fields or []):
            raise SystemExit("playlist has no 'show' column; run ./demo.sh --scan")

        self.photos = {}      # i -> (bright, dim) PhotoImage
        self.cells = {}       # i -> dict(frame, imglabel)

        root.title(f"Demo playlist curator  -  {os.path.basename(playlist)}")
        root.configure(bg=BG)
        self._build_toolbar()
        self._build_grid()
        self._refresh_count()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Control-s>", lambda e: self.save())

    # ---------- UI ----------
    def _build_toolbar(self):
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(side="top", fill="x", padx=8, pady=6)

        def btn(txt, cmd):
            b = tk.Button(bar, text=txt, command=cmd, bg="#333", fg=FG,
                          activebackground="#444", activeforeground=FG,
                          relief="flat", padx=10, pady=4)
            b.pack(side="left", padx=3)
            return b

        btn("Show all", lambda: self.set_all(True))
        btn("Hide all", lambda: self.set_all(False))
        btn("Invert", self.invert)
        btn("Only no-helmet", self.only_nohelmet)
        self.save_btn = btn("Save  (Ctrl+S)", self.save)
        self.count = tk.Label(bar, text="", bg=BG, fg=FG, font=("TkDefaultFont", 11, "bold"))
        self.count.pack(side="right", padx=8)
        tk.Label(bar, text="click a thumbnail to show / hide", bg=BG, fg="#9a9a9a").pack(side="right")

    def _build_grid(self):
        wrap = tk.Frame(self.root, bg=BG)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        vsb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>",
                        lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        # mouse wheel (X11/XWayland uses Button-4/5; others MouseWheel)
        for seq, d in (("<Button-4>", -1), ("<Button-5>", 1)):
            self.canvas.bind_all(seq, lambda e, d=d: self.canvas.yview_scroll(d, "units"))
        self.canvas.bind_all("<MouseWheel>",
                             lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))

        print(f"loading {len(self.rows)} thumbnails ...")
        for i, row in enumerate(self.rows):
            self._make_cell(i, row)
        print("ready")

    def _load_photo(self, path):
        im = Image.open(path).convert("RGB")
        w = self.thumb_w
        h = max(1, int(im.height * w / im.width))
        im = im.resize((w, h))
        bright = ImageTk.PhotoImage(im)
        dim = ImageTk.PhotoImage(ImageEnhance.Brightness(im).enhance(0.35))
        return bright, dim

    def _make_cell(self, i, row):
        r, c = divmod(i, self.cols)
        try:
            self.photos[i] = self._load_photo(row["path"])
        except Exception as e:
            print("skip", row.get("path"), e)
            return
        shown = truthy(row.get("show", "1"))
        frame = tk.Frame(self.inner, bg=GREEN if shown else RED, bd=0)
        frame.grid(row=r, column=c, padx=4, pady=4)
        img = tk.Label(frame, bd=0)
        img.pack(padx=3, pady=(3, 0))
        st = row.get("state", "")
        cap = tk.Label(frame, bg="#111", fg=STATE_FG.get(st, FG),
                       text=f'#{row.get("idx", i)}  h{row.get("with_helmet","?")}/'
                            f'n{row.get("without_helmet","?")}  {st}',
                       font=("TkDefaultFont", 8), anchor="w")
        cap.pack(fill="x", padx=3, pady=(0, 3))
        for w in (frame, img, cap):
            w.bind("<Button-1>", lambda e, i=i: self.toggle(i))
        self.cells[i] = {"frame": frame, "img": img}
        self._paint(i)

    def _paint(self, i):
        shown = truthy(self.rows[i].get("show", "1"))
        bright, dim = self.photos[i]
        self.cells[i]["frame"].configure(bg=GREEN if shown else RED)
        self.cells[i]["img"].configure(image=bright if shown else dim)

    # ---------- actions ----------
    def toggle(self, i):
        self.rows[i]["show"] = "0" if truthy(self.rows[i].get("show", "1")) else "1"
        self._paint(i)
        self._mark_dirty()

    def set_all(self, on):
        for i in range(len(self.rows)):
            self.rows[i]["show"] = "1" if on else "0"
            if i in self.cells:
                self._paint(i)
        self._mark_dirty()

    def invert(self):
        for i in range(len(self.rows)):
            self.rows[i]["show"] = "0" if truthy(self.rows[i].get("show", "1")) else "1"
            if i in self.cells:
                self._paint(i)
        self._mark_dirty()

    def only_nohelmet(self):
        for i, row in enumerate(self.rows):
            try:
                nh = int(row.get("without_helmet", 0) or 0)
            except ValueError:
                nh = 0
            row["show"] = "1" if nh > 0 else "0"
            if i in self.cells:
                self._paint(i)
        self._mark_dirty()

    def _mark_dirty(self):
        self.dirty = True
        self._refresh_count()

    def _refresh_count(self):
        shown = sum(1 for r in self.rows if truthy(r.get("show", "1")))
        star = " *" if self.dirty else ""
        self.count.configure(text=f"{shown} shown / {len(self.rows)} total{star}")

    def save(self):
        with open(self.playlist, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=self.fields)
            w.writeheader()
            for row in self.rows:
                row["show"] = "1" if truthy(row.get("show", "1")) else "0"
                w.writerow(row)
        self.dirty = False
        self._refresh_count()
        print(f"saved {self.playlist}")

    def on_close(self):
        if self.dirty and not messagebox.askyesno(
                "Unsaved changes", "You have unsaved changes. Quit without saving?"):
            return
        self.root.destroy()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--playlist", default=os.path.join(here, "runs/demo_playlist.csv"))
    ap.add_argument("--cols", type=int, default=6)
    ap.add_argument("--thumb", type=int, default=175, help="thumbnail width px")
    args = ap.parse_args()

    if not os.path.exists(args.playlist):
        raise SystemExit(f"no playlist at {args.playlist}\nrun ./demo.sh --scan first")

    root = tk.Tk()
    root.geometry("1180x820")
    Curator(root, args.playlist, args.cols, args.thumb)
    root.mainloop()


if __name__ == "__main__":
    main()
