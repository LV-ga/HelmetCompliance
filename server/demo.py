"""Live classroom demo for the helmet-compliance project.

One window, three sources you can switch between live:
    [1] CAMERA   - your webcam (the "live" wow factor)
    [2] VIDEO    - the CC0 Tainan street clip (reliable, in-domain)
    [3] DATASET  - cycles labelled test images (most reliable; shows the model working)

For each frame it runs the pretrained YOLO helmet model, counts
helmet / no-helmet riders, computes a rolling compliance rate, decides
ok / warn / alert, and (optionally) drives the ESP32 LED through Firebase
on the same command path the node listens on.

Privacy by design: detected head/rider regions are blurred on screen,
no frames are ever saved, and no plates/identities are detected.

Controls (also shown on screen):
    1 / 2 / 3   switch to camera / video / dataset
    n  or SPACE next dataset image  (in video/camera: pause / resume)
    b           toggle privacy blur
    f           toggle Firebase LED feedback
    r           reset the rolling compliance window
    q  or ESC   quit

Run it with the convenience launcher from the repo root:
    ./demo.sh                 # starts in dataset mode
    ./demo.sh --start camera
    ./demo.sh --no-cloud      # don't touch the LED (offline)
"""

import argparse
import collections
import glob
import os
import random
import time

import cv2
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


def find_images(dataset_dir):
    exts = ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.PNG")
    imgs = []
    for sub in ("", "**/"):
        for e in exts:
            imgs += glob.glob(os.path.join(dataset_dir, sub + e), recursive=True)
    imgs = sorted(set(imgs))
    random.Random(42).shuffle(imgs)
    return imgs


def fit_height(frame, target_h):
    h, w = frame.shape[:2]
    if h == target_h:
        return frame
    scale = target_h / h
    return cv2.resize(frame, (int(w * scale), target_h), interpolation=cv2.INTER_AREA)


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


def banner(canvas, mode, paused, blur_on, cloud_on):
    w = canvas.shape[1]
    bar = canvas[0:40, :].copy()
    cv2.rectangle(canvas, (0, 0), (w, 40), DARK, -1)
    cv2.addWeighted(bar, 0.25, canvas[0:40, :], 0.75, 0, canvas[0:40, :])
    tag = {"camera": "[1] CAMERA", "video": "[2] VIDEO", "dataset": "[3] DATASET"}[mode]
    if paused:
        tag += "  (paused)"
    cv2.putText(canvas, tag, (14, 27), FONT, 0.7, WHITE, 2)
    hints = "1 cam  2 video  3 data   n/SPACE next   b blur:%s   f LED:%s   q quit" % (
        "on" if blur_on else "off", "on" if cloud_on else "off")
    (hw, _), _ = cv2.getTextSize(hints, FONT, 0.5, 1)
    cv2.putText(canvas, hints, (w - hw - 14, 26), FONT, 0.5, (200, 200, 200), 1)


def status_bar(frame, wh, nh, compliance, state, caption):
    """Append a status bar below the frame and return the taller canvas."""
    w = frame.shape[1]
    barh = 96
    canvas = cv2.copyMakeBorder(frame, 0, barh, 0, 0, cv2.BORDER_CONSTANT, value=DARK)
    y0 = frame.shape[0]
    cv2.putText(canvas, f"WITH HELMET: {wh}", (16, y0 + 34), FONT, 0.8, GREEN, 2)
    cv2.putText(canvas, f"NO HELMET: {nh}", (16, y0 + 72), FONT, 0.8, RED, 2)

    comp = "n/a" if compliance is None else f"{compliance * 100:.0f}%"
    cv2.putText(canvas, "COMPLIANCE", (int(w * 0.42), y0 + 34), FONT, 0.6, WHITE, 1)
    cv2.putText(canvas, comp, (int(w * 0.42), y0 + 76), FONT, 1.1, WHITE, 2)

    # big state chip on the right
    c = STATE_COLOR.get(state, GREY)
    bx1, by1, bx2, by2 = w - 230, y0 + 14, w - 16, y0 + 82
    cv2.rectangle(canvas, (bx1, by1), (bx2, by2), c, -1)
    label = state.upper()
    (lw, lh), _ = cv2.getTextSize(label, FONT, 1.2, 3)
    cv2.putText(canvas, label, (bx1 + (bx2 - bx1 - lw) // 2, by1 + (by2 - by1 + lh) // 2),
                FONT, 1.2, (20, 20, 20), 3)

    if caption:
        cap = caption if len(caption) < 60 else "..." + caption[-57:]
        cv2.putText(canvas, cap, (int(w * 0.42), y0 + 92), FONT, 0.45, (170, 170, 170), 1)
    return canvas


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


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.path.join(here, "models/helmet.pt"))
    ap.add_argument("--start", choices=["camera", "video", "dataset"], default="dataset")
    ap.add_argument("--camera", default="0", help="webcam index")
    ap.add_argument("--video", default=os.path.join(here, "data/videos/taiwan_crossing_720p.mp4"))
    ap.add_argument("--dataset", default=os.path.join(here, "data/testset_dl/extracted/test"))
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--window", type=int, default=30)
    ap.add_argument("--ok-thr", type=float, default=0.90)
    ap.add_argument("--warn-thr", type=float, default=0.60)
    ap.add_argument("--dwell", type=float, default=3.0, help="seconds per dataset image")
    ap.add_argument("--min-interval", type=float, default=2.0)
    ap.add_argument("--height", type=int, default=680, help="display height")
    ap.add_argument("--no-cloud", action="store_true")
    args = ap.parse_args()

    print("loading model ...")
    model = YOLO(args.model)
    cat = classify_names(model.names)
    print("classes:", model.names, "->", cat)

    images = find_images(args.dataset)
    print(f"dataset images: {len(images)}")

    cloud = Cloud(enabled=not args.no_cloud, min_interval=args.min_interval)

    mode = args.start
    if mode == "dataset" and not images:
        print("no dataset images found; starting in video mode")
        mode = "video"

    cap = None
    img_idx = 0
    img_shown_at = 0.0
    paused = False
    blur_on = True
    helm_hist = collections.deque(maxlen=args.window)
    nohelm_hist = collections.deque(maxlen=args.window)
    current_image = None  # cached loaded dataset image

    def open_stream(src):
        nonlocal cap
        if cap is not None:
            cap.release()
        s = int(src) if str(src).isdigit() else src
        cap = cv2.VideoCapture(s)
        if not cap.isOpened():
            print(f"!! cannot open {src}")
            cap = None

    def switch(new_mode):
        nonlocal mode, paused, current_image, img_shown_at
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
            img_shown_at = 0.0

    if mode in ("camera", "video"):
        open_stream(args.camera if mode == "camera" else args.video)

    win = "Helmet Compliance - Live Demo"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)

    def read_frame():
        """Return (frame, caption) for the current mode, or (None, None)."""
        nonlocal img_idx, img_shown_at, current_image
        if mode == "dataset":
            if not images:
                return None, None
            now = time.time()
            if current_image is None or (not paused and now - img_shown_at >= args.dwell):
                if current_image is not None:
                    img_idx = (img_idx + 1) % len(images)
                current_image = cv2.imread(images[img_idx])
                img_shown_at = now
                helm_hist.clear()
                nohelm_hist.clear()
            return (None if current_image is None else current_image.copy(),
                    os.path.basename(images[img_idx]))
        # camera / video
        if cap is None:
            return None, None
        if paused:
            return read_frame.last, read_frame.last_cap
        ok, frame = cap.read()
        if not ok:
            if mode == "video":  # loop the clip
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = cap.read()
            if not ok:
                return None, None
        read_frame.last = frame
        read_frame.last_cap = "webcam" if mode == "camera" else os.path.basename(args.video)
        return frame, read_frame.last_cap
    read_frame.last = None
    read_frame.last_cap = None

    try:
        while True:
            frame, caption = read_frame()
            if frame is not None:
                res = model.predict(frame, conf=args.conf, verbose=False)[0]
                dets = []
                for b in res.boxes:
                    kind = cat.get(int(b.cls[0]), "other")
                    if kind in ("helmet", "nohelmet"):
                        x1, y1, x2, y2 = b.xyxy[0].tolist()
                        dets.append((x1, y1, x2, y2, kind, float(b.conf[0])))

                wh = sum(1 for d in dets if d[4] == "helmet")
                nh = sum(1 for d in dets if d[4] == "nohelmet")
                helm_hist.append(wh)
                nohelm_hist.append(nh)
                th, tn = sum(helm_hist), sum(nohelm_hist)
                compliance = (th / (th + tn)) if (th + tn) > 0 else None
                state = decide_state(compliance, args.ok_thr, args.warn_thr)
                cloud.push(state)

                frame = fit_height(frame, args.height)
                # rescale detections to the resized frame
                sh = args.height / res.orig_shape[0]
                dets_s = [(x1 * sh, y1 * sh, x2 * sh, y2 * sh, k, c)
                          for (x1, y1, x2, y2, k, c) in dets]
                draw_boxes(frame, dets_s, blur_on)
                canvas = status_bar(frame, wh, nh, compliance, state, caption)
                banner(canvas, mode, paused, blur_on, cloud.enabled and cloud.fb is not None)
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
                    img_idx = (img_idx + 1) % len(images) if images else 0
                    current_image = None
                else:
                    paused = not paused
            elif key == ord("b"):
                blur_on = not blur_on
            elif key == ord("f"):
                on = cloud.toggle()
                print("LED feedback:", "on" if on else "off")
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
