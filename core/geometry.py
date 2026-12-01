"""Hand drawing and fingertip smoothing helpers for the Air Piano."""

import cv2

# Hand Landmarker: 21 points per hand. 0 = wrist, 4 = thumb tip, 8 = index tip,
# 12 = middle tip, 16 = ring tip, 20 = pinky tip.
HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),            # thumb
    (0, 5), (5, 6), (6, 7), (7, 8),            # index
    (5, 9), (9, 10), (10, 11), (11, 12),       # middle
    (9, 13), (13, 14), (14, 15), (15, 16),     # ring
    (13, 17), (17, 18), (18, 19), (19, 20),    # pinky
    (0, 17),                                   # palm edge
]


# The knuckle each fingertip bends around (for "bend" tap detection).
KNUCKLE = {4: 2, 8: 5, 12: 9, 16: 13, 20: 17}


def hand_size(landmarks, width, height):
    """Wrist-to-middle-knuckle distance (in image heights). Dividing by this
    makes the bend the same whether your hand is near or far from the camera."""
    a, b = landmarks[0], landmarks[9]
    dx = (a.x - b.x) * width / height
    dy = a.y - b.y
    return max((dx * dx + dy * dy) ** 0.5, 1e-3)


def pinch_gap(world_landmarks, landmarks, width, height):
    """Distance between thumb tip (4) and index tip (8).

    Uses MediaPipe's 3D "world" landmarks (in metres) when available, so the
    gap is the same whether the hand is near/far or turned. Otherwise falls
    back to the picture, divided by the hand size.
    """
    if world_landmarks:
        a, b = world_landmarks[4], world_landmarks[8]
        return ((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2) ** 0.5
    a, b = landmarks[4], landmarks[8]
    dx = (a.x - b.x) * width / height
    return ((dx * dx + (a.y - b.y) ** 2) ** 0.5) / hand_size(landmarks, width, height) * 0.09


def hand_labels(hand_landmarks, handedness, mirror=True):
    """A different name ("Left"/"Right") for every hand.

    MediaPipe sometimes calls BOTH hands "Right". Then both index fingers got
    the same name and only one of them could play. With two hands we use
    their position instead: the hand further left on screen is "Left".
    """
    labels = [h[0].category_name for h in handedness]
    if len(hand_landmarks) == 2:
        xs = [(1 - lms[0].x) if mirror else lms[0].x for lms in hand_landmarks]   # wrist x on screen
        left = 0 if xs[0] <= xs[1] else 1
        labels = ["Left" if i == left else "Right" for i in range(2)]
    return labels


def scale_for_display(frame, height):
    """Make the (small, fast) camera picture bigger for the window only.
    Landmarks are 0..1 fractions, so they still fit after scaling."""
    if not height or frame.shape[0] == height:
        return frame
    f = height / frame.shape[0]
    return cv2.resize(frame, None, fx=f, fy=f, interpolation=cv2.INTER_LINEAR)


def to_pixels(landmarks, width, height, mirror=False):
    """Convert MediaPipe's 0..1 landmark coordinates to pixel (x, y) tuples."""
    pts = []
    for lm in landmarks:
        x = 1.0 - lm.x if mirror else lm.x
        pts.append((int(x * width), int(lm.y * height)))
    return pts


def draw_hand(img, pts, line_color=(255, 200, 0), dot_color=(0, 0, 255)):
    """Draw one hand (21 points) from the Hand Landmarker on img (in place)."""
    for a, b in HAND_CONNECTIONS:
        cv2.line(img, pts[a], pts[b], line_color, 2, cv2.LINE_AA)
    for i, p in enumerate(pts):
        r = 5 if i in (4, 8, 12, 16, 20) else 3   # fingertips a bit bigger
        cv2.circle(img, p, r, dot_color, -1, cv2.LINE_AA)


class Smoother:
    """Exponential moving average: blends each new point with the last one.

    This removes the small jitter in fingertip positions, so a key is not
    pressed and released many times while your finger stands still.
    """

    def __init__(self, amount):
        self.amount = amount   # 0 = no smoothing
        self.state = {}

    def __call__(self, key, x, y):
        if key in self.state:
            px, py = self.state[key]
            x = self.amount * px + (1 - self.amount) * x
            y = self.amount * py + (1 - self.amount) * y
        self.state[key] = (x, y)
        return x, y

    def forget_except(self, keys):
        self.state = {k: v for k, v in self.state.items() if k in keys}
