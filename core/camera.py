"""Webcam + the MediaPipe hand tracker."""

import sys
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
    return cap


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
