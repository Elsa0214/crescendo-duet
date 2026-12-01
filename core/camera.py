"""Webcam + the MediaPipe hand tracker."""

import sys
import threading
import time

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

from core.config import CFG
from core.models import model_path


def open_camera():
    """Open the webcam. Returns None if no camera can be opened."""
    cam = CFG["camera"]
    # On Windows, DirectShow (CAP_DSHOW) opens the webcam much faster.
    backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
    cap = cv2.VideoCapture(cam["index"], backend)
    if not cap.isOpened():
        cap = cv2.VideoCapture(cam["index"])
    if not cap.isOpened():
        return None
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, cam["width"])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cam["height"])
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)   # always give us the newest frame
    return BackgroundCamera(cap)


class BackgroundCamera:
    """Reads the webcam in a background thread.

    Without this the app did everything one after the other: wait for the
    camera (~67 ms), then find the hands (~25 ms), then draw - only ~7 frames
    per second. Now the camera fetches the next picture WHILE the app works on
    the current one. It behaves like cv2.VideoCapture (read / release).
    """

    def __init__(self, cap):
        self.cap = cap
        self.frame, self.count, self.ok = None, 0, True
        self.seen = 0          # number of the last picture the app used
        self.new = threading.Condition()
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, frame = self.cap.read()
            with self.new:
                self.ok, self.frame = ok, frame
                self.count += 1
                self.new.notify_all()
            if not ok:
                break

    def read(self):
        """Return the newest picture we haven't used yet (waits up to 1 s)."""
        with self.new:
            self.new.wait_for(lambda: self.count != self.seen or not self.ok, timeout=1.0)
            self.seen = self.count
            return self.ok and self.frame is not None, self.frame

    def release(self):
        self.running = False
        self.cap.release()


class Tracker:
    """Runs a MediaPipe landmarker in VIDEO mode.

    VIDEO mode follows your hands from frame to frame (smoother than looking at
    each picture alone), but it needs a timestamp in milliseconds that always
    goes up. We make one from the clock.
    """

    def __init__(self, landmarker):
        self.landmarker = landmarker
        self.t0 = time.monotonic()
        self.last_ts = -1

    def detect(self, bgr):
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)   # MediaPipe wants RGB
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        ts = max(int((time.monotonic() - self.t0) * 1000), self.last_ts + 1)
        self.last_ts = ts
        return self.landmarker.detect_for_video(image, ts)


def hand_tracker():
    options = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(
            model_asset_path=model_path("hand_landmarker.task")),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
        min_hand_detection_confidence=0.5,
        min_hand_presence_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    return Tracker(vision.HandLandmarker.create_from_options(options))
