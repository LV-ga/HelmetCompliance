"""Live classroom demo for the helmet-compliance project.

One window, three sources you can switch between live:
    [1] CAMERA   - your webcam (the "live" wow factor)
    [2] VIDEO    - the CC0 Tainan street clip (reliable, in-domain)
    [3] DATASET  - plays a curated playlist of labelled test images

For each frame it runs the pretrained YOLO helmet model, counts
helmet / no-helmet riders, computes a rolling compliance rate, decides
ok / warn / alert, and (optionally) drives the ESP32 LED through Firebase
on the same command path the node listens on.

Privacy by design: detected head/rider regions are blurred on screen,
no frames are ever saved, and no plates/identities are detected.

----------------------------------------------------------------------
Curating the dataset playlist (do this once, before class)
----------------------------------------------------------------------
    ./demo.sh --scan

This runs the model over every dataset image, keeps ONLY the ones that
actually detect a rider (empty images are left out of the demo), and writes
    runs/demo_playlist.csv   - full data for each kept image
    runs/demo_contact_sheet_NN.jpg - thumbnails to review (private; not for class)

To HIDE an image from the demo without deleting anything, open
runs/demo_playlist.csv and set its `show` column from 1 to 0. The row and
the image file both stay exactly where they are; the demo just skips it.

The normal demo (./demo.sh) then plays only rows with show=1, in order.
Without a playlist it falls back to scanning the folder live and still
skips any image with no detections.

----------------------------------------------------------------------
Controls (also shown on screen)
----------------------------------------------------------------------
    1 / 2 / 3   switch to camera / video / dataset
    n  or SPACE next dataset image  (in video/camera: pause / resume)
    p           previous dataset image
    b           toggle privacy blur
    f           toggle Firebase LED feedback
    r           reset the rolling compliance window
    q  or ESC   quit
"""

import argparse
import collections
import csv
import glob
import math
import os
import random
import time

import cv2
import numpy as np
from ultralytics import YOLO

from compliance import blur_boxes, classify_names, decide_state

# ----- colours (BGR) -----
GREEN = (60, 190, 60)
RED = (40, 40, 230)
YELLOW = (40, 205, 235)
GREY = (120, 120, 120)
DARK = (28, 28, 28)
WHITE = (245, 245, 245)
STATE_COLOR = {"ok": GREEN, "warn": YELLOW, "alert": RED, "off": GREY}
FONT = cv2.FONT_HERSHEY_SIMPLEX
MIN_W = 1040  # pad narrow (portrait) frames to this width so the UI never overlaps


def find_images(dataset_dir):
    exts = ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.PNG")
    imgs = []
    for sub in ("", "**/"):
        for e in exts:
            imgs += glob.glob(os.path.join(dataset_dir, sub + e), recursive=True)
    imgs = sorted(set(imgs))
    random.Random(42).shuffle(imgs)
    return imgs


def detect(model, cat, frame, conf):
    """Return list of (x1,y1,x2,y2, kind, conf) for helmet/nohelmet only."""
    res = model.predict(frame, conf=conf, verbose=False)[0]
    dets = []
    for b in res.boxes:
        kind = cat.get(int(b.cls[0]), "other")
        if kind in ("helmet", "nohelmet"):
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            dets.append((x1, y1, x2, y2, kind, float(b.conf[0])))
    return dets


def summarise(dets):
    wh = sum(1 for d in dets if d[4] == "helmet")
    nh = sum(1 for d in dets if d[4] == "nohelmet")
    compliance = (wh / (wh + nh)) if (wh + nh) > 0 else None
    confs = [d[5] for d in dets]
    mean_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
    return wh, nh, compliance, mean_conf


def fit_height(frame, target_h):
    h, w = frame.shape[:2]
    if h == target_h:
        return frame
    scale = target_h / h
    return cv2.resize(frame, (int(w * scale), target_h), interpolation=cv2.INTER_AREA)


def letterbox_width(frame, min_w):
    """Pad a narrow frame left/right with dark bars so there is room for the UI."""
    h, w = frame.shape[:2]
    if w >= min_w:
        return frame
    pad = min_w - w
    left = pad // 2
    return cv2.copyMakeBorder(frame, 0, 0, left, pad - left,
                              cv2.BORDER_CONSTANT, value=DARK)


def draw_boxes(frame, dets, blur_on):
    """dets: list of (x1,y1,x2,y2, kind, conf). Blur first, then draw on top."""
    if blur_on:
        blur_boxes(frame, [(d[0], d[1], d[2], d[3]) for d in dets])
    for x1, y1, x2, y2, kind, conf in dets:
        c = GREEN if kind == "helmet" else RED
        p1, p2 = (int(x1), int(y1)), (int(x2), int(y2))
        cv2.rectangle(frame, p1, p2, c, 3)
        txt = f"{'HELMET' if kind == 'helmet' else 'NO HELMET'} {conf:.2f}"
        (tw, th), _ = cv2.getTextSize(txt, FONT, 0.6, 2)
        ty = max(0, p1[1] - th - 8)
        cv2.rectangle(frame, (p1[0], ty), (p1[0] + tw + 10, ty + th + 10), c, -1)
        cv2.putText(frame, txt, (p1[0] + 5, ty + th + 2), FONT, 0.6, (20, 20, 20), 2)
    return frame


def banner(canvas, mode, paused, blur_on, cloud_on, counter=""):
    w = canvas.shape[1]
    bar = canvas[0:40, :].copy()
    cv2.rectangle(canvas, (0, 0), (w, 40), DARK, -1)
    cv2.addWeighted(bar, 0.25, canvas[0:40, :], 0.75, 0, canvas[0:40, :])
    tag = {"camera": "[1] CAMERA", "video": "[2] VIDEO", "dataset": "[3] DATASET"}[mode]
    if counter:
        tag += "  " + counter
    if paused:
        tag += "  (paused)"
    cv2.putText(canvas, tag, (14, 27), FONT, 0.7, WHITE, 2)
    (tw, _), _ = cv2.getTextSize(tag, FONT, 0.7, 2)

    hints = "1/2/3 src   n/p img   b blur:%s   f LED:%s   q quit" % (
        "on" if blur_on else "off", "on" if cloud_on else "off")
    (hw, _), _ = cv2.getTextSize(hints, FONT, 0.5, 1)
    if w - hw - 14 > 14 + tw + 30:          # only draw hints if they clear the tag
        cv2.putText(canvas, hints, (w - hw - 14, 26), FONT, 0.5, (200, 200, 200), 1)
    else:
        short = "q quit"
        (sw, _), _ = cv2.getTextSize(short, FONT, 0.5, 1)
        cv2.putText(canvas, short, (w - sw - 14, 26), FONT, 0.5, (200, 200, 200), 1)


def status_bar(frame, wh, nh, compliance, state):
    w = frame.shape[1]
    barh = 96
    canvas = cv2.copyMakeBorder(frame, 0, barh, 0, 0, cv2.BORDER_CONSTANT, value=DARK)
    y0 = frame.shape[0]
    cv2.putText(canvas, f"WITH HELMET: {wh}", (16, y0 + 34), FONT, 0.8, GREEN, 2)
    cv2.putText(canvas, f"NO HELMET: {nh}", (16, y0 + 72), FONT, 0.8, RED, 2)

    comp = "n/a" if compliance is None else f"{compliance * 100:.0f}%"
    cv2.putText(canvas, "COMPLIANCE", (int(w * 0.42), y0 + 34), FONT, 0.6, WHITE, 1)
    cv2.putText(canvas, comp, (int(w * 0.42), y0 + 76), FONT, 1.1, WHITE, 2)

    c = STATE_COLOR.get(state, GREY)
    bx1, by1, bx2, by2 = w - 230, y0 + 14, w - 16, y0 + 82
    cv2.rectangle(canvas, (bx1, by1), (bx2, by2), c, -1)
    label = state.upper()
    (lw, lh), _ = cv2.getTextSize(label, FONT, 1.2, 3)
    cv2.putText(canvas, label, (bx1 + (bx2 - bx1 - lw) // 2, by1 + (by2 - by1 + lh) // 2),
                FONT, 1.2, (20, 20, 20), 3)
    return canvas


# ---------------------------------------------------------------- scan / playlist

PLAYLIST_FIELDS = ["show", "idx", "with_helmet", "without_helmet",
                   "compliance", "state", "mean_conf", "path"]


def contact_sheet(entries, out_prefix, cols=6, thumb_w=260, blur_on=False, per_page=48):
    """entries: list of dicts with path, idx, wh, nh, state, dets. Write JPG pages."""
    cell_w, cell_h, lab = thumb_w, int(thumb_w * 0.6), 24
    pages = math.ceil(len(entries) / per_page) or 1
    written = []
    for pg in range(pages):
        chunk = entries[pg * per_page:(pg + 1) * per_page]
        rows = math.ceil(len(chunk) / cols)
        canvas_h = rows * (cell_h + lab)
        sheet = np.full((canvas_h, cols * cell_w, 3), 30, dtype="uint8")
        for i, e in enumerate(chunk):
            r, c = divmod(i, cols)
            img = cv2.imread(e["path"])
            if img is None:
                continue
            if blur_on:
                blur_boxes(img, [(d[0], d[1], d[2], d[3]) for d in e["dets"]])
            thumb = cv2.resize(img, (cell_w, cell_h), interpolation=cv2.INTER_AREA)
            x, y = c * cell_w, r * (cell_h + lab)
            sheet[y:y + lab, x:x + cell_w] = DARK
            cv2.putText(sheet, f'#{e["idx"]}  h{e["wh"]}/n{e["nh"]}',
                        (x + 6, y + 17), FONT, 0.5, WHITE, 1)
            sheet[y + lab:y + lab + cell_h, x:x + cell_w] = thumb
            col = STATE_COLOR.get(e["state"], GREY)
            cv2.rectangle(sheet, (x + 1, y + lab + 1), (x + cell_w - 2, y + lab + cell_h - 2), col, 3)
        out = f"{out_prefix}_{pg + 1:02d}.jpg"
        cv2.imwrite(out, sheet)
        written.append(out)
    return written


def run_scan(model, cat, images, conf, playlist_path, sheet_prefix,
             sheet_cols, sheet_blur, max_scan):
    if max_scan:
        images = images[:max_scan]
    print(f"scanning {len(images)} images for detections ...")
    entries = []
    t0 = time.time()
    for i, path in enumerate(images):
        img = cv2.imread(path)
        if img is None:
            continue
        dets = detect(model, cat, img, conf)
        if not dets:
            continue  # hide empties from the demo
        wh, nh, compliance, mean_conf = summarise(dets)
        state = decide_state(compliance)
        entries.append({"path": path, "idx": len(entries), "wh": wh, "nh": nh,
                        "compliance": compliance, "state": state,
                        "mean_conf": mean_conf, "dets": dets})
        if (i + 1) % 25 == 0:
            print(f"  {i + 1}/{len(images)}  kept {len(entries)}  "
                  f"({(i + 1) / max(1e-9, time.time() - t0):.1f} img/s)")

    os.makedirs(os.path.dirname(playlist_path) or ".", exist_ok=True)
    with open(playlist_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PLAYLIST_FIELDS)
        w.writeheader()
        for e in entries:
            w.writerow({"show": 1, "idx": e["idx"], "with_helmet": e["wh"],
                        "without_helmet": e["nh"],
                        "compliance": "" if e["compliance"] is None else round(e["compliance"], 3),
                        "state": e["state"], "mean_conf": e["mean_conf"], "path": e["path"]})

    sheets = contact_sheet(entries, sheet_prefix, cols=sheet_cols, blur_on=sheet_blur)

    # ---- print the full data to the terminal ----
    print("\n================ SELECTED IMAGES (full data) ================")
    print(f"{'#':>4}  {'helmet':>6} {'nohelm':>6} {'compl':>6} {'state':>5}  file")
    for e in entries:
        comp = "  n/a" if e["compliance"] is None else f"{e['compliance'] * 100:4.0f}%"
        print(f"{e['idx']:>4}  {e['wh']:>6} {e['nh']:>6} {comp:>6} {e['state']:>5}  "
              f"{os.path.basename(e['path'])}")
    kept = len(entries)
    nh_imgs = sum(1 for e in entries if e["nh"] > 0)
    print("=============================================================")
    print(f"kept {kept} images with detections "
          f"({nh_imgs} contain a no-helmet rider, {kept - nh_imgs} all-compliant).")
    print(f"playlist : {playlist_path}")
    print(f"thumbs   : {', '.join(sheets)}")
    print("\nTo HIDE an image from the demo (without deleting it): open the playlist")
    print("CSV and set its `show` column to 0. Re-run ./demo.sh to play the rest.")


def load_playlist(playlist_path):
    """Return the list of image paths whose show=1 (in file order)."""
    paths = []
    with open(playlist_path, newline="") as f:
        for row in csv.DictReader(f):
            if str(row.get("show", "1")).strip() in ("1", "true", "True", "yes"):
                p = row["path"]
                if os.path.exists(p):
                    paths.append(p)
    return paths


# ---------------------------------------------------------------- cloud

class Cloud:
    """Lazy, failure-tolerant Firebase command writer (drives the LED)."""

    def __init__(self, enabled, min_interval):
        self.enabled = enabled
        self.min_interval = min_interval
        self.fb = None
        self.cfg = None
        self.last_state = None
        self.last_write = 0.0
        if enabled:
            self._connect()

    def _connect(self):
        try:
            import config
            from firebase_rtdb import FirebaseRTDB
            self.cfg = config
            self.fb = FirebaseRTDB(config.FB_API_KEY, config.FB_DB_URL,
                                   config.FB_EMAIL, config.FB_PASSWORD)
            print("cloud connected, uid:", self.fb.uid)
        except Exception as e:
            print("cloud disabled (connect failed):", e)
            self.enabled = False
            self.fb = None

    def toggle(self):
        if self.fb is None and not self.enabled:
            self.enabled = True
            self._connect()
        else:
            self.enabled = not self.enabled
        return self.enabled and self.fb is not None

    def push(self, state):
        if not (self.enabled and self.fb) or state == "off":
            return
        now = time.time()
        if state == self.last_state or now - self.last_write < self.min_interval:
            return
        try:
            cmd_id = f"demo-{int(now)}"
            self.fb.put(self.cfg.command_path(self.fb.uid), {"state": state, "cmd_id": cmd_id})
            self.last_state, self.last_write = state, now
            print(f"[{time.strftime('%H:%M:%S')}] LED -> {state}")
        except Exception as e:
            print("cloud push failed:", e)


# ---------------------------------------------------------------- main

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.path.join(here, "models/helmet.pt"))
    ap.add_argument("--start", choices=["camera", "video", "dataset"], default="dataset")
    ap.add_argument("--camera", default="0")
    ap.add_argument("--video", default=os.path.join(here, "data/videos/taiwan_crossing_720p.mp4"))
    ap.add_argument("--dataset", default=os.path.join(here, "data/testset_dl/extracted/test"))
    ap.add_argument("--playlist", default=os.path.join(here, "runs/demo_playlist.csv"))
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--window", type=int, default=30)
    ap.add_argument("--ok-thr", type=float, default=0.90)
    ap.add_argument("--warn-thr", type=float, default=0.60)
    ap.add_argument("--dwell", type=float, default=3.0, help="seconds per dataset image")
    ap.add_argument("--min-interval", type=float, default=2.0)
    ap.add_argument("--height", type=int, default=680)
    ap.add_argument("--no-cloud", action="store_true")
    # scan / curation
    ap.add_argument("--scan", action="store_true", help="build the dataset playlist and exit")
    ap.add_argument("--max-scan", type=int, default=0, help="limit images scanned (0 = all)")
    ap.add_argument("--sheet-cols", type=int, default=6)
    ap.add_argument("--sheet-blur", action="store_true", help="blur faces on the review thumbnails")
    args = ap.parse_args()

    print("loading model ...")
    model = YOLO(args.model)
    cat = classify_names(model.names)
    print("classes:", model.names, "->", cat)

    if args.scan:
        images = find_images(args.dataset)
        if not images:
            raise SystemExit(f"no images under {args.dataset}")
        sheet_prefix = os.path.join(os.path.dirname(args.playlist) or ".", "demo_contact_sheet")
        run_scan(model, cat, images, args.conf, args.playlist, sheet_prefix,
                 args.sheet_cols, args.sheet_blur, args.max_scan)
        return

    # dataset source: curated playlist if present, else live folder (skips empties)
    playlist_mode = os.path.exists(args.playlist)
    if playlist_mode:
        images = load_playlist(args.playlist)
        print(f"playlist: {len(images)} images shown (show=1) from {args.playlist}")
    else:
        images = find_images(args.dataset)
        print(f"no playlist yet (run ./demo.sh --scan); live folder: {len(images)} images, "
              f"empties will be skipped")

    cloud = Cloud(enabled=not args.no_cloud, min_interval=args.min_interval)

    mode = args.start
    if mode == "dataset" and not images:
        print("no dataset images; starting in video mode")
        mode = "video"

    cap = None
    img_idx = 0
    img_shown_at = 0.0
    current_image = None
    paused = False
    blur_on = True
    helm_hist = collections.deque(maxlen=args.window)
    nohelm_hist = collections.deque(maxlen=args.window)

    def open_stream(src):
        nonlocal cap
        if cap is not None:
            cap.release()
        s = int(src) if str(src).isdigit() else src
        cap = cv2.VideoCapture(s)
        if not cap.isOpened():
            print(f"!! cannot open {src}")
            cap = None

    def load_current():
        nonlocal current_image, img_shown_at
        current_image = cv2.imread(images[img_idx]) if images else None
        img_shown_at = time.time()
        helm_hist.clear()
        nohelm_hist.clear()

    def step_image(delta):
        nonlocal img_idx
        if images:
            img_idx = (img_idx + delta) % len(images)
            load_current()

    def switch(new_mode):
        nonlocal mode, paused, current_image
        if new_mode == mode:
            return
        mode = new_mode
        paused = False
        helm_hist.clear()
        nohelm_hist.clear()
        if mode == "camera":
            open_stream(args.camera)
        elif mode == "video":
            open_stream(args.video)
        else:
            current_image = None

    if mode in ("camera", "video"):
        open_stream(args.camera if mode == "camera" else args.video)

    win = "Helmet Compliance - Live Demo"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    last_cam_frame = [None]

    def read_frame():
        nonlocal current_image, img_shown_at
        if mode == "dataset":
            if not images:
                return None, None
            now = time.time()
            if current_image is None:
                load_current()
            elif not paused and now - img_shown_at >= args.dwell:
                step_image(1)
            return (current_image.copy() if current_image is not None else None,
                    os.path.basename(images[img_idx]))
        if cap is None:
            return None, None
        if paused:
            return last_cam_frame[0], ("webcam" if mode == "camera" else os.path.basename(args.video))
        ok, frame = cap.read()
        if not ok:
            if mode == "video":
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
            if not ok:
                return None, None
        last_cam_frame[0] = frame
        return frame, ("webcam" if mode == "camera" else os.path.basename(args.video))

    try:
        while True:
            frame, caption = read_frame()
            if frame is not None:
                dets = detect(model, cat, frame, args.conf)

                # fallback live-skip: hide empty dataset images when no playlist
                if mode == "dataset" and not playlist_mode and not dets:
                    step_image(1)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        break
                    continue

                wh = sum(1 for d in dets if d[4] == "helmet")
                nh = sum(1 for d in dets if d[4] == "nohelmet")
                helm_hist.append(wh)
                nohelm_hist.append(nh)
                th, tn = sum(helm_hist), sum(nohelm_hist)
                compliance = (th / (th + tn)) if (th + tn) > 0 else None
                state = decide_state(compliance, args.ok_thr, args.warn_thr)
                cloud.push(state)

                disp = fit_height(frame, args.height)
                sh = disp.shape[0] / frame.shape[0]
                dets_s = [(x1 * sh, y1 * sh, x2 * sh, y2 * sh, k, c)
                          for (x1, y1, x2, y2, k, c) in dets]
                draw_boxes(disp, dets_s, blur_on)
                disp = letterbox_width(disp, MIN_W)     # pad narrow frames so the UI fits
                canvas = status_bar(disp, wh, nh, compliance, state)
                counter = (f"{img_idx + 1}/{len(images)}" if mode == "dataset" and images else "")
                banner(canvas, mode, paused, blur_on, cloud.enabled and cloud.fb is not None, counter)
                cv2.setWindowTitle(win, f"Helmet Compliance - {caption or mode}")
                cv2.imshow(win, canvas)

            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            elif key == ord("1"):
                switch("camera")
            elif key == ord("2"):
                switch("video")
            elif key == ord("3"):
                switch("dataset")
            elif key in (ord("n"), ord(" ")):
                if mode == "dataset":
                    step_image(1)
                else:
                    paused = not paused
            elif key == ord("p") and mode == "dataset":
                step_image(-1)
            elif key == ord("b"):
                blur_on = not blur_on
            elif key == ord("f"):
                print("LED feedback:", "on" if cloud.toggle() else "off")
            elif key == ord("r"):
                helm_hist.clear()
                nohelm_hist.clear()
    finally:
        if cap is not None:
            cap.release()
        cv2.destroyAllWindows()
        print("demo closed")


if __name__ == "__main__":
    main()
