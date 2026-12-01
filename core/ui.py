"""Drawing helpers for the OpenCV windows: text, panels, wrapped paragraphs."""

import textwrap

import cv2
import numpy as np

WINDOW = "Crescendo Duet"

# Colours are BGR (blue, green, red) in OpenCV.
GOLD = (90, 200, 245)
WHITE = (255, 255, 255)
GREY = (170, 170, 170)
GREEN = (120, 220, 120)
ORANGE = (0, 165, 255)
RED = (80, 80, 240)
DARK = (28, 22, 20)


def open_window():
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW, 1280, 720)


def window_closed():
    """True if the user clicked the window's X button."""
    try:
        return cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1
    except cv2.error:
        return True


def text(img, s, org, scale=0.8, color=WHITE, thickness=2, center=False, right=False):
    """Text with a dark outline so it is readable on any background.
    center=True: org is the middle of the text; right=True: org is its right end."""
    font = cv2.FONT_HERSHEY_SIMPLEX
    if center or right:
        (w, _), _ = cv2.getTextSize(s, font, scale, thickness)
        org = (int(org[0] - (w / 2 if center else w)), org[1])
    # Dark outline: the same text in black, shifted 1-2 px in every direction.
    # (A thicker black stroke spaces the letters wider, so its last letter
    # stuck out as a "ghost" letter next to the text.)
    d = 1 if scale < 0.75 else 2
    for dx, dy in ((-d, 0), (d, 0), (0, -d), (0, d), (-d, -d), (d, d), (-d, d), (d, -d)):
        cv2.putText(img, s, (org[0] + dx, org[1] + dy), font, scale, (0, 0, 0), thickness, cv2.LINE_AA)
    cv2.putText(img, s, org, font, scale, color, thickness, cv2.LINE_AA)


def panel(img, x0, y0, x1, y1, alpha=0.6, color=(0, 0, 0)):
    """Darken a rectangle so text on top of the video is easy to read."""
    h, w = img.shape[:2]
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
    if x1 <= x0 or y1 <= y0:
        return
    roi = img[y0:y1, x0:x1]
    roi[:] = (roi * (1 - alpha) + np.array(color) * alpha).astype(np.uint8)


def paragraph(img, s, x, y, width_chars=70, scale=0.65, color=WHITE, line_h=30):
    """Draw a long text, wrapped into lines. Returns the y below the last line."""
    for block in str(s).split("\n"):
        for line in textwrap.wrap(block, width_chars) or [""]:
            text(img, line, (x, y), scale, color, 1)
            y += line_h
    return y


def blank(w=1280, h=720):
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = DARK
    return img


def results_screen(title, lines, get_ai_text, ai_label="AI recap"):
    """End-of-session screen. Waits for the AI text, then for any key.

    get_ai_text() returns None while the LLM is still writing.
    """
    dots = 0
    while True:
        img = blank()
        text(img, title, (60, 80), 1.3, GOLD, 3)
        y = 140
        for line in lines:
            text(img, line, (60, y), 0.8, WHITE, 2)
            y += 40
        y += 20
        text(img, ai_label, (60, y), 0.9, GOLD, 2)
        ai = get_ai_text()
        if ai is None:
            dots = (dots + 1) % 30
            text(img, "The AI is writing" + "." * (dots // 10 + 1), (60, y + 45), 0.7, GREY, 1)
        else:
            paragraph(img, ai, 60, y + 45, width_chars=85)
            text(img, "Press any key to go back to the menu", (60, 690), 0.7, GREY, 1)
        cv2.imshow(WINDOW, img)
        key = cv2.waitKey(30) & 0xFF
        if window_closed() or (ai is not None and key != 255):
            return
