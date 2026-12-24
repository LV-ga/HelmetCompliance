"""Pure helpers for the detector, kept separate so they can be unit-tested
without importing ultralytics / Firebase / config."""

import cv2


def classify_names(names):
    """Map each model class id -> 'helmet' | 'nohelmet' | 'other'.

    Handles the various spellings different models use:
    'With helmet', 'without_helmet', 'no-helmet', 'Hardhat', 'NO-Hardhat', ...
    """
    mapping = {}
    for idx, name in names.items():
        n = name.lower().replace("-", "").replace("_", "").replace(" ", "")
        if "nohelmet" in n or "withouthelmet" in n or "nohardhat" in n:
            mapping[idx] = "nohelmet"
        elif "helmet" in n or "hardhat" in n:
            mapping[idx] = "helmet"
        else:
            mapping[idx] = "other"
    return mapping


def decide_state(compliance, ok_thr=0.90, warn_thr=0.60):
    """Rolling compliance fraction -> LED/awareness state."""
    if compliance is None:
        return "off"          # nothing detected -> leave the LED as it was
    if compliance >= ok_thr:
        return "ok"
    if compliance >= warn_thr:
        return "warn"
    return "alert"


def blur_boxes(frame, boxes_xyxy):
    """Privacy: Gaussian-blur each detected head/rider region on the displayed
    frame. The model's detections are the heads, so this reliably hides faces
    without needing a separate face detector. Raw frames are never stored."""
    h, w = frame.shape[:2]
    for (x1, y1, x2, y2) in boxes_xyxy:
        x1, y1 = max(0, int(x1)), max(0, int(y1))
        x2, y2 = min(w, int(x2)), min(h, int(y2))
        roi = frame[y1:y2, x1:x2]
        if roi.size:
            frame[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (0, 0), 12)
    return frame
