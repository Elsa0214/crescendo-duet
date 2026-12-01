"""Downloads the MediaPipe hand model on first use and keeps it in models/."""

import os
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS_DIR = os.path.join(ROOT, "models")

MODEL_URLS = {
    "hand_landmarker.task":
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
        "hand_landmarker/float16/latest/hand_landmarker.task",
}


def model_path(name):
    """Return the local path of a model, downloading it if it is missing."""
    os.makedirs(MODELS_DIR, exist_ok=True)
    path = os.path.join(MODELS_DIR, name)
    if not os.path.exists(path):
        tmp = path + ".part"
        urllib.request.urlretrieve(MODEL_URLS[name], tmp)
        os.replace(tmp, path)
    return path
