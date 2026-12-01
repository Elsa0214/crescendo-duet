"""Crescendo Duet - Air Piano. Start here.

Run:   .venv\\Scripts\\python main.py            (menu)
  or   .venv\\Scripts\\python main.py piano      (straight into the Air Piano;
                                                 "test" = webcam test)
"""

import subprocess
import sys

import cv2

from core import camera, ui
from core import geometry as g
from core.config import CFG, path

MENU = [("1", "Air Piano", "play a see-through piano in the air"),
        ("2", "Webcam test", "check that your hands are tracked"),
        ("H", "History page", "open past sessions and melodies in the browser"),
        ("Q", "Quit", "")]


def draw_menu():
    img = ui.blank()
    ui.text(img, "Crescendo Duet", (640, 160), 2.2, ui.GOLD, 4, center=True)
    ui.text(img, "A piano you play in the air - all you need is a webcam", (640, 215), 0.8, ui.GREY, 1, center=True)
    y = 320
    for key, name, desc in MENU:
        ui.text(img, f"[{key}]", (360, y), 0.9, ui.GOLD, 2)
        ui.text(img, name, (440, y), 0.9, ui.WHITE, 2)
        ui.text(img, desc, (720, y), 0.6, ui.GREY, 1)
        y += 60
    ui.text(img, "Video is processed live on this computer and never saved.", (640, 680), 0.6, ui.GREY, 1, center=True)
    return img


def webcam_test(cap, hands):
    """Day 1 check: the 21-point hand skeletons on the live webcam."""
    mirror = CFG["camera"]["mirror"]
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        result = hands.detect(frame)          # detect before mirroring
        if mirror:
            frame = cv2.flip(frame, 1)
        frame = g.scale_for_display(frame, CFG["camera"].get("display_height"))
        h, w = frame.shape[:2]
        for hand_lms in result.hand_landmarks:
            g.draw_hand(frame, g.to_pixels(hand_lms, w, h, mirror=mirror))
        ui.panel(frame, 0, 0, w, 50, 0.55)
        ui.text(frame, f"WEBCAM TEST  |  hands: {len(result.hand_landmarks)}  |  Q back to menu",
                (15, 33), 0.8, ui.GOLD)
        cv2.imshow(ui.WINDOW, frame)
        if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27) or ui.window_closed():
            break


def open_history():
    """Start the Streamlit history page in its own process (opens the browser)."""
    subprocess.Popen([sys.executable, "-m", "streamlit", "run", path("history.py")], cwd=path())


def already_running():
    """Only one copy of the app may run: Windows gives the webcam to one
    program only, so a second copy got only black pictures (found in testing).
    Holding a local network port works as a simple lock that disappears by
    itself when the app closes. Returns True if another copy holds it."""
    import socket
    global _lock
    _lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        _lock.bind(("127.0.0.1", 47823))
        return False
    except OSError:
        return True


def main():
    ui.open_window()
    if already_running():
        img = ui.blank()
        ui.text(img, "Crescendo Duet is already open in another window.", (640, 330), 0.9, ui.WHITE, 2, center=True)
        ui.text(img, "Close it first (Q), then start again. Press any key.", (640, 375), 0.9, ui.GREY, 2, center=True)
        cv2.imshow(ui.WINDOW, img)
        cv2.waitKey(0)
        return
    img = ui.blank()
    ui.text(img, "Starting camera and loading the hand model...", (640, 360), 1.0, ui.GOLD, 2, center=True)
    cv2.imshow(ui.WINDOW, img)
    cv2.waitKey(1)

    cap = camera.open_camera()
    if cap is None:
        img = ui.blank()
        ui.text(img, "No webcam found. Check that no other app is using it,", (640, 330), 0.9, ui.WHITE, 2, center=True)
        ui.text(img, "or change camera: index in config.yaml. Press any key.", (640, 375), 0.9, ui.WHITE, 2, center=True)
        cv2.imshow(ui.WINDOW, img)
        cv2.waitKey(0)
        return

    from modes import air_piano
    hands = camera.hand_tracker()

    first = sys.argv[1].lower() if len(sys.argv) > 1 else None
    pending = {"piano": "1", "test": "2"}.get(first)

    try:
        while True:
            if pending:
                key, pending = pending, None
            else:
                cv2.imshow(ui.WINDOW, draw_menu())
                k = cv2.waitKey(50) & 0xFF
                if ui.window_closed():
                    break
                key = chr(k).upper() if k != 255 else ""
            if key == "1":
                air_piano.run(cap, hands)
            elif key == "2":
                webcam_test(cap, hands)
            elif key == "H":
                open_history()
            elif key in ("Q", "\x1b"):
                break
            if ui.window_closed():
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
        from core import logger
        logger.wait_for_uploads()   # let the last session reach n8n first


if __name__ == "__main__":
    main()
