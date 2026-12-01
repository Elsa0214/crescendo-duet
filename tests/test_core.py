"""Quick checks that run without a webcam.

Run:   .venv\\Scripts\\python -m pytest tests      (if pytest is installed)
  or   .venv\\Scripts\\python tests\\test_core.py
"""

import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import logger  # noqa: E402
from core.sound import INSTRUMENTS, note_freq, render_wav, tone  # noqa: E402
from modes.air_piano import Keyboard, TapDetector  # noqa: E402

NOTES = ["C4", "D4", "E4", "F4", "G4", "A4", "B4", "C5", "D5", "E5"]


def make_taps():
    kb = Keyboard(NOTES, top=0.6, bottom=0.97, left=0.0, right=1.0)
    return kb, TapDetector(kb, press_depth=0.05, release_depth=0.02, min_repeat_s=0.1)


def test_note_freq():
    assert abs(note_freq("A4") - 440) < 1e-9
    assert abs(note_freq("C4") - 261.6256) < 1e-3
    assert abs(note_freq("E5") - 659.2551) < 1e-3


def test_tones():
    for inst in INSTRUMENTS:
        w = tone("C4", inst)
        assert w.ndim == 1 and len(w) > 10000
        assert abs(np.max(np.abs(w)) - 0.22) < 1e-6
    assert render_wav([{"t": 0, "note": "C4"}, {"t": 0.5, "note": "E4"}])[:4] == b"RIFF"


def test_key_at():
    kb, _ = make_taps()
    assert kb.key_at(0.0) == 0
    assert kb.key_at(0.999) == 9
    assert kb.key_at(0.35) == 3
    assert kb.key_at(1.2) is None


def test_black_keys():
    from modes.air_piano import note_range
    notes = note_range("C4", "C6")
    assert len(notes) == 25 and notes[1] == "C#4" and notes[-1] == "C6"
    assert len(note_range("C4", "C6", black_keys=False)) == 15
    kb = Keyboard(notes, top=0.6, bottom=0.9, left=0.0, right=1.0)
    w = 1 / 15                                   # one white key
    assert kb.key_at(0.5 * w, 0.65) == 0         # middle of C4 -> C4
    assert kb.key_at(1.0 * w, 0.65) == 1         # border C4|D4, top part -> C#4
    assert kb.key_at(1.0 * w, 0.85) in (0, 2)    # same x but below the black key -> white
    assert notes[kb.key_at(3.0 * w, 0.65)] in ("E4", "F4")   # border E|F: no black key there
    assert kb.key_at(14.5 * w, 0.65) == 24       # last key -> C6
    assert notes[kb.key_at(4.0 * w, 0.65)] == "F#4"         # border F|G
    assert notes[kb.key_at(5.0 * w, 0.65)] == "G#4"         # border G|A


def test_tap_plays_once_until_lifted():
    _, taps = make_taps()
    f = ("Right", 8)
    assert taps.update({f: (0.05, 0.50)}, 0.00) == []      # hovering above the keys
    assert taps.update({f: (0.05, 0.70)}, 0.05) == [0]     # taps down onto C4
    assert taps.update({f: (0.05, 0.72)}, 0.30) == []      # stays down: no repeat
    assert taps.update({f: (0.05, 0.63)}, 0.40) == []      # jitter between the lines: no repeat
    assert taps.update({f: (0.05, 0.70)}, 0.50) == []
    assert taps.update({f: (0.05, 0.55)}, 0.60) == []      # lifts above the release line
    assert taps.update({f: (0.05, 0.70)}, 0.70) == [0]     # plays again


def test_chord_and_lost_finger():
    _, taps = make_taps()
    pressed = taps.update({("Left", 8): (0.05, 0.7), ("Right", 8): (0.45, 0.7)}, 0.0)
    assert sorted(pressed) == [0, 4]                       # C4 + G4 together
    assert taps.held_keys() == {0, 4}
    taps.update({("Right", 8): (0.45, 0.7)}, 0.2)          # left hand leaves the camera
    assert taps.held_keys() == {4}
    assert taps.update({("Left", 8): (0.05, 0.7)}, 0.4) == [0]


def test_min_repeat():
    _, taps = make_taps()
    f = ("Right", 4)
    assert taps.update({f: (0.5, 0.7)}, 0.00) == [5]
    taps.update({f: (0.5, 0.5)}, 0.03)
    assert taps.update({f: (0.5, 0.7)}, 0.06) == []        # too fast: ignored
    taps.update({f: (0.5, 0.5)}, 0.08)
    assert taps.update({f: (0.5, 0.7)}, 0.20) == [5]


def test_thumb_needs_deeper_tap():
    kb = Keyboard(NOTES, top=0.6, bottom=0.97, left=0.0, right=1.0)
    taps = TapDetector(kb, press_depth=0.05, release_depth=0.02, min_repeat_s=0.1, thumb_extra=0.03)
    # 0.67 is below the normal press line (0.65) but above the thumb's (0.68).
    assert taps.update({("Right", 8): (0.05, 0.67)}, 0.0) == [0]   # index finger plays
    assert taps.update({("Right", 4): (0.45, 0.67)}, 0.0) == []    # resting thumb doesn't
    assert taps.update({("Right", 4): (0.45, 0.70)}, 0.2) == [4]   # a real thumb tap does


def test_one_note_per_hand():
    kb = Keyboard(NOTES, top=0.6, bottom=0.97, left=0.0, right=1.0)
    taps = TapDetector(kb, press_depth=0.05, release_depth=0.02, min_repeat_s=0.1, hand_lock_s=0.15)
    mid, ring = ("Right", 12), ("Right", 16)
    # Middle finger taps deep, ring finger dips along a little: only middle plays.
    assert taps.update({mid: (0.45, 0.72), ring: (0.55, 0.66)}, 0.00) == [4]
    # Ring finger goes a bit deeper one frame later: still ignored (it dipped along).
    assert taps.update({mid: (0.45, 0.72), ring: (0.55, 0.70)}, 0.03) == []
    assert taps.held_keys() == {4}
    # Both lift, then the ring finger taps on its own: now it plays.
    taps.update({mid: (0.45, 0.5), ring: (0.55, 0.5)}, 0.30)
    assert taps.update({mid: (0.45, 0.5), ring: (0.55, 0.70)}, 0.40) == [5]
    # The other hand is not blocked: a chord with two hands still works.
    taps.update({ring: (0.55, 0.5)}, 0.60)
    both = taps.update({("Left", 8): (0.05, 0.7), ring: (0.55, 0.7)}, 0.70)
    assert sorted(both) == [0, 5]


def test_bend_mode():
    kb = Keyboard(NOTES, top=0.6, bottom=0.97, left=0.0, right=1.0)
    bend = {"press": 0.12, "release": 0.05, "adapt": 2.0}
    taps = TapDetector(kb, 0.05, 0.02, 0.1, bend=bend)
    f = ("Right", 8)
    # Hand hovers over the keys, finger relaxed (bend 0.3): learns "relaxed".
    for i in range(10):
        assert taps.update({f: (0.45, 0.70, 0.30)}, i * 0.03) == []
    # Whole hand moves DOWN a lot, finger not bending: no note.
    assert taps.update({f: (0.45, 0.85, 0.30)}, 0.33) == []
    # Whole hand moves SIDEWAYS: no note.
    assert taps.update({f: (0.15, 0.85, 0.31)}, 0.36) == []
    # Finger bends quickly: plays the key under it (x 0.15 -> D4).
    assert taps.update({f: (0.15, 0.86, 0.45)}, 0.40) == [1]
    assert taps.update({f: (0.15, 0.86, 0.46)}, 0.45) == []     # held: no repeat
    taps.update({f: (0.15, 0.85, 0.31)}, 0.60)                  # straightens
    assert taps.update({f: (0.15, 0.86, 0.45)}, 0.80) == [1]    # taps again
    # A finger that sags SLOWLY never plays (relaxed bend follows it).
    taps.update({f: (0.15, 0.85, 0.30)}, 1.0)
    out = [taps.update({f: (0.15, 0.85, 0.30 + 0.005 * i)}, 1.0 + i * 0.03) for i in range(1, 40)]
    assert all(o == [] for o in out)


def test_warmup():
    kb = Keyboard(NOTES, top=0.6, bottom=0.97, left=0.0, right=1.0)
    taps = TapDetector(kb, 0.05, 0.02, 0.1, warmup_s=0.5)
    f = ("Right", 8)
    assert taps.update({f: (0.05, 0.70)}, 0.0) == []    # hand appears already low: no note
    taps.update({f: (0.05, 0.50)}, 0.3)                 # lifts
    assert taps.update({f: (0.05, 0.70)}, 0.4) == []    # still warming up
    taps.update({f: (0.05, 0.50)}, 0.5)
    assert taps.update({f: (0.05, 0.70)}, 0.7) == [0]   # after 0.5 s: plays


def test_pinch():
    from modes.air_piano import PinchDetector, note_range
    notes = note_range("C4", "C6")
    kb = Keyboard(notes, top=0.6, bottom=0.9, left=0.0, right=1.0)
    p = PinchDetector(kb, close=0.035, open_=0.055, min_repeat_s=0.1)
    w = 1 / 15
    x_c4 = 0.5 * w                                       # middle of C4
    assert p.update({"Right": (x_c4, 0.75, 0.08)}, 0.0) == []    # open hand: nothing
    assert p.update({"Right": (x_c4, 0.75, 0.02)}, 0.1) == [0]   # pinch -> C4
    assert p.update({"Right": (x_c4, 0.75, 0.01)}, 0.3) == []    # still pinched: no repeat
    assert p.update({"Right": (x_c4, 0.75, 0.045)}, 0.4) == []   # half open (between lines): no repeat
    assert p.held_keys() == {0}
    assert p.update({"Right": (x_c4, 0.75, 0.07)}, 0.5) == []    # opens
    assert p.update({"Right": (x_c4, 0.75, 0.02)}, 0.6) == [0]   # pinch again -> plays again
    # Pinch far above the keyboard: nothing, and moving down while pinched doesn't play.
    p2 = PinchDetector(kb, 0.035, 0.055, 0.1)
    assert p2.update({"Left": (x_c4, 0.2, 0.02)}, 0.0) == []
    assert p2.update({"Left": (x_c4, 0.75, 0.02)}, 0.2) == []
    # Two hands pinch at the same time: two notes (chord).
    p3 = PinchDetector(kb, 0.035, 0.055, 0.1)
    both = p3.update({"Left": (x_c4, 0.75, 0.02), "Right": (4.5 * w, 0.75, 0.02)}, 0.0)
    assert sorted(notes[k] for k in both) == ["C4", "G4"]
    # Warm-up: a hand that just appeared pinched does not play.
    p4 = PinchDetector(kb, 0.035, 0.055, 0.1, warmup_s=0.5)
    assert p4.update({"Right": (x_c4, 0.75, 0.02)}, 0.0) == []


def test_pinch_gap():
    from types import SimpleNamespace as NS
    from core.geometry import pinch_gap
    world = [NS(x=0, y=0, z=0) for _ in range(21)]
    world[4] = NS(x=0.0, y=0.0, z=0.0)
    world[8] = NS(x=0.03, y=0.04, z=0.0)                 # 5 cm apart
    assert abs(pinch_gap(world, None, 640, 480) - 0.05) < 1e-9


def test_hand_labels():
    from types import SimpleNamespace as NS
    from core.geometry import hand_labels

    def hand(wrist_x):
        return [NS(x=wrist_x, y=0.5)] * 21

    right = [NS(category_name="Right")]
    # MediaPipe calls both hands "Right": they must still get different names.
    # (mirror=True: camera x 0.8 is on the LEFT of the screen)
    assert hand_labels([hand(0.8), hand(0.3)], [right, right]) == ["Left", "Right"]
    assert hand_labels([hand(0.3), hand(0.8)], [right, right]) == ["Right", "Left"]
    # One hand: keep MediaPipe's own label.
    assert hand_labels([hand(0.5)], [right]) == ["Right"]
    assert hand_labels([], []) == []


def test_song_guess():
    from core import songs
    tw = "C4 C4 G4 G4 A4 A4 G4 F4 F4 E4 E4 D4 D4 C4".split()
    assert songs.guess(tw)[0] == "Twinkle Twinkle Little Star"
    wrong = tw[:5] + ["B4"] + tw[6:]                      # one wrong note
    assert songs.guess(wrong)[0] == "Twinkle Twinkle Little Star"
    started_on_d = "D4 D4 A4 A4 B4 B4 A4 G4 G4 F4".split()  # same tune, other key
    assert songs.guess(started_on_d)[0] == "Twinkle Twinkle Little Star"
    assert songs.guess("E4 E4 F4 G4 G4 F4 E4 D4".split())[0] == "Ode to Joy (Beethoven)"
    assert songs.guess("E4 D4 C4 D4 E4 E4 E4".split())[0] == "Mary Had a Little Lamb"
    assert songs.guess("E4 E4 E4 E4 E4 E4 E4 G4 C4 D4 E4".split())[0] == "Jingle Bells"
    assert songs.guess("C5 A4 E5 D4 B4 F4 C5 G4 E5 C4".split())[0] is None   # random
    assert songs.guess(["C4", "D4"])[0] is None                              # too short
    ev = songs.events("Hot Cross Buns")
    assert ev[0] == {"t": 0.0, "note": "E4"} and ev[3]["t"] > ev[2]["t"] + songs.BEAT


def test_log_row_columns():
    row = logger.make_row(notes_played=40, not_a_column=1)
    assert list(row) == logger.COLUMNS
    assert row["notes_played"] == 40 and "not_a_column" not in row


def test_hand_tracker_loads():
    from core.camera import hand_tracker
    blackframe = np.zeros((480, 640, 3), np.uint8)
    assert hand_tracker().detect(blackframe).hand_landmarks == []


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    for t in tests:
        t()
        print("ok  ", t.__name__)
    print(f"All {len(tests)} tests passed.")
