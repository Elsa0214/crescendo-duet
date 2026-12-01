"""Air Piano: see-through keys over the webcam; tap down with a fingertip to play.

How a tap works (the "two lines" trick, called hysteresis):
  - Each fingertip is "up" until it goes BELOW the press line -> the key under
    it plays once, and the finger is now "down".
  - It must come back ABOVE the release line (a bit higher) before it can play
    again. The gap between the two lines stops one tap from playing twice.

Keys: R = record on/off, P = play back, S = save melody (AI names it),
      G = guess the song you played and play the real version,
      F = switch mode: pinch (default) / 10 fingers tap / index fingers tap,
      I = change instrument, Q or Esc = end session.
"""

import json
import os
import textwrap
import threading
import time
from collections import Counter
from datetime import datetime

import cv2

from core import geometry as g
from core import logger, recap, songs, ui
from core.config import CFG, path
from core.sound import INSTRUMENTS, Player

P = CFG["air_piano"]


NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_range(lowest, highest, black_keys=True):
    """'C4', 'C6' -> ['C4', 'C#4', 'D4', ... 'C6'] (without the '#' ones if black_keys is off)."""
    def number(n):
        return int(n[-1]) * 12 + NAMES.index(n[:-1])
    out = [f"{NAMES[i % 12]}{i // 12}" for i in range(number(lowest), number(highest) + 1)]
    return out if black_keys else [n for n in out if "#" not in n]


class Keyboard:
    """Where the keys are, like a real piano. Everything is in 0..1 image coordinates.

    White keys sit side by side. Black keys ('#' notes) are narrower and sit
    on the border between two white keys, covering only the top part.
    """

    def __init__(self, notes, top, bottom, left=0.02, right=0.98,
                 black_width=0.55, black_height=0.6):
        self.notes, self.top, self.bottom = notes, top, bottom
        self.left, self.right = left, right
        self.white = [i for i, n in enumerate(notes) if "#" not in n]
        self.key_w = (right - left) / len(self.white)          # width of a white key
        self.black_bottom = top + black_height * (bottom - top)
        self.x = {}                                            # note index -> (x0, x1)
        for pos, i in enumerate(self.white):
            self.x[i] = (left + pos * self.key_w, left + (pos + 1) * self.key_w)
        self.black = []
        for i, n in enumerate(notes):
            if "#" in n and i > 0 and i - 1 in self.x:         # sits right of the white key before it
                border = self.x[i - 1][1]
                half = black_width * self.key_w / 2
                self.x[i] = (border - half, border + half)
                self.black.append(i)

    def key_at(self, x, y=None):
        """Index of the key under (x, y), or None if outside the keyboard.
        Black keys win in the top part (they lie on top of the white keys);
        below the black keys (y deeper than black_bottom) only white keys count."""
        if not (self.left <= x < self.right):
            return None
        if y is None or y < self.black_bottom:
            for i in self.black:
                x0, x1 = self.x[i]
                if x0 <= x < x1:
                    return i
        pos = min(int((x - self.left) / self.key_w), len(self.white) - 1)
        return self.white[pos]

    def rect_px(self, i, w, h):
        x0, x1 = self.x[i]
        y1 = self.black_bottom if i in self.black else self.bottom
        return int(x0 * w), int(self.top * h), int(x1 * w), int(y1 * h)


class TapDetector:
    """Turns fingertip positions into key presses (see the top of this file)."""

    THUMB = 4   # MediaPipe landmark number of the thumb tip

    def __init__(self, keyboard, press_depth, release_depth, min_repeat_s, thumb_extra=0.0,
                 hand_lock_s=0.0, bend=None, warmup_s=0.0):
        self.kb = keyboard
        self.press_y = keyboard.top + press_depth
        self.release_y = keyboard.top + release_depth
        self.thumb_extra = thumb_extra
        self.min_repeat = min_repeat_s
        # One note per hand per tap: when one finger plays, the other fingers
        # of the SAME hand can't play for this long (they just dipped along).
        # 0 = off (every finger is free, allows one-hand chords).
        self.hand_lock = hand_lock_s
        self.warmup = warmup_s
        # "Bend mode" (see bend_change): None = only use the press line.
        # Otherwise a dict with press / release / adapt (see config.yaml).
        self.bend = bend
        self.relaxed = {}      # finger -> its usual (relaxed) bend, learned while playing
        self.first_seen = {}   # finger -> when it appeared (for the warm-up)
        self.last_now = None   # time of the previous update (to know the frame time)
        self.down = {}         # finger -> key index it is holding (None = ignored)
        self.last_press = {}   # finger -> time of its last press
        self.hand_last = {}    # hand ("Left"/"Right") -> time it last played

    def bend_change(self, fid, bend):
        """How much more this finger is bent than when it is relaxed.

        bend = how far the fingertip is below its own knuckle (in hand sizes).
        Moving the whole hand moves tip AND knuckle, so bend stays the same;
        only bending the finger (a real tap) changes it.
        """
        return bend - self.relaxed.setdefault(fid, bend)

    def learn_relaxed(self, fid, bend, dt):
        """Slowly follow the finger's resting bend, so a finger that sags
        slowly is never mistaken for a tap - only a QUICK bend is.
        dt = seconds since the last frame, so it works at 10 or 30 frames/s."""
        r = self.relaxed.get(fid, bend)
        self.relaxed[fid] = r + min(1.0, self.bend["adapt"] * dt) * (bend - r)

    def is_pressing(self, fid, vals):
        """For the red circles: would this finger count as pressed right now?"""
        press_y, _ = self.lines_for(fid)
        if self.bend and len(vals) == 3:
            return vals[1] > self.kb.top and self.bend_change(fid, vals[2]) > self.bend["press"]
        return vals[1] > press_y

    def lines_for(self, fid):
        """(press line, release line) for one finger. fid = (hand, landmark).
        The thumb's lines are lower, because it naturally hangs lower."""
        extra = self.thumb_extra if fid[1] == self.THUMB else 0.0
        return self.press_y + extra, self.release_y + extra

    def update(self, fingers, now):
        """fingers: {finger_id: (x, y)} or {finger_id: (x, y, bend)}.
        Returns the key indexes pressed now."""
        dt = 0.0 if self.last_now is None else min(max(now - self.last_now, 0.0), 0.2)
        self.last_now = now
        # 1) Find fingers that are tapping right now ("candidates").
        candidates = {}        # hand -> [(how strong, finger, key), ...]
        for fid, vals in fingers.items():
            x, y = vals[0], vals[1]
            press_y, release_y = self.lines_for(fid)
            use_bend = self.bend is not None and len(vals) == 3
            warming_up = now - self.first_seen.setdefault(fid, now) < self.warmup

            if use_bend:
                change = self.bend_change(fid, vals[2])
                if fid in self.down:
                    if change < self.bend["release"]:   # finger straightened again
                        del self.down[fid]
                    continue
                # Tap = a quick bend while the fingertip is over the keys.
                tapping = (change > self.bend["press"] and not warming_up
                           and self.kb.top < y < self.kb.bottom + 0.05)
                strength = change
                if not tapping:
                    self.learn_relaxed(fid, vals[2], dt)
            else:
                if fid in self.down:
                    if y < release_y:               # lifted above the release line
                        del self.down[fid]
                    continue
                tapping = press_y < y < self.kb.bottom + 0.05 and not warming_up
                strength = y - press_y

            too_soon = now - self.last_press.get(fid, -1e9) < self.min_repeat
            key = self.kb.key_at(x, y)
            if tapping and key is not None and not too_soon:
                candidates.setdefault(fid[0], []).append((strength, fid, key))

        # 2) Decide which candidates really play.
        pressed = []
        for hand, cands in candidates.items():
            if self.hand_lock <= 0:
                winners = cands                 # every finger plays (one-hand chords)
            elif now - self.hand_last.get(hand, -1e9) < self.hand_lock:
                winners = []                    # this hand just played: these dipped along
            else:
                winners = [max(cands)]          # only the deepest finger = the one you tapped
                self.hand_last[hand] = now
            for depth, fid, key in cands:
                if (depth, fid, key) in winners:
                    self.down[fid] = key
                    self.last_press[fid] = now
                    pressed.append(key)
                else:
                    self.down[fid] = None       # ignored until it is lifted again

        # A finger that disappeared from the camera counts as lifted.
        for fid in list(self.down):
            if fid not in fingers:
                del self.down[fid]
        for d in (self.relaxed, self.first_seen):
            for fid in list(d):
                if fid not in fingers:
                    del d[fid]                  # re-learn when the hand comes back
        return pressed

    def held_keys(self):
        return {k for k in self.down.values() if k is not None}


class PinchDetector:
    """Pinch to play: touch thumb and index finger together -> the key under
    the pinch plays. Open the pinch to play again.

    Why: tapping in the air needs the camera to judge how DEEP a finger goes,
    which one webcam does badly, and you feel nothing. Two fingertips touching
    is easy to see, and you feel every note. One note per hand at a time.
    """

    def __init__(self, keyboard, close, open_, min_repeat_s, warmup_s=0.0):
        self.kb = keyboard
        self.close, self.open = close, open_   # gap (metres) to play / to release
        self.min_repeat = min_repeat_s
        self.warmup = warmup_s
        self.down = {}         # hand -> key it is holding (None = pinched off the keys)
        self.last_press = {}   # hand -> time of its last note
        self.first_seen = {}   # hand -> when it appeared

    def key_for(self, x, y):
        """The key under a pinch at (x, y), or None if it's not near the keys."""
        if not (self.kb.top - 0.08 < y < self.kb.bottom + 0.05):
            return None
        return self.kb.key_at(x, max(y, self.kb.top + 0.01))

    def update(self, pinches, now):
        """pinches: {hand: (x, y, gap)} = pinch point (0..1) and the distance
        between thumb tip and index tip. Returns the keys that play now."""
        pressed = []
        for hand, (x, y, gap) in pinches.items():
            warming_up = now - self.first_seen.setdefault(hand, now) < self.warmup
            if hand in self.down:
                if gap > self.open:             # pinch opened -> ready again
                    del self.down[hand]
                continue
            if gap < self.close:
                key = self.key_for(x, y)
                too_soon = now - self.last_press.get(hand, -1e9) < self.min_repeat
                if key is not None and not warming_up and not too_soon:
                    self.down[hand] = key
                    self.last_press[hand] = now
                    pressed.append(key)
                else:
                    self.down[hand] = None      # pinched off the keys: open first
        for d in (self.down, self.first_seen):
            for hand in list(d):
                if hand not in pinches:         # hand left the camera
                    del d[hand]
        return pressed

    def held_keys(self):
        return {k for k in self.down.values() if k is not None}


HOVER = (235, 195, 110)   # light blue (BGR): the key your finger is above


def draw_keyboard(img, kb, held, flash, now, hover=(), show_line=True):
    """held/flash = keys playing now (gold). hover = keys a finger is above,
    i.e. the key that WILL play if you dip now (light blue)."""
    h, w = img.shape[:2]
    a = P["key_opacity"]

    def colour_of(i, base):
        if i in held or now - flash.get(i, -1) < 0.25:
            return ui.GOLD
        return HOVER if i in hover else base

    # White keys first (see-through), then black keys on top (darker).
    for group, colour, alpha in ((kb.white, (245, 245, 245), a), (kb.black, (25, 25, 25), min(1, a * 2.2))):
        overlay = img.copy()
        for i in group:
            x0, y0, x1, y1 = kb.rect_px(i, w, h)
            cv2.rectangle(overlay, (x0 + 1, y0), (x1 - 1, y1), colour_of(i, colour), -1)
        cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0, img)
        for i in group:
            x0, y0, x1, y1 = kb.rect_px(i, w, h)
            cv2.rectangle(img, (x0 + 1, y0), (x1 - 1, y1), (40, 40, 40), 1)
            if i in kb.white:   # label white keys at the bottom: C4, D4 ...
                ui.text(img, kb.notes[i], ((x0 + x1) // 2, y1 - 10), 0.5, ui.WHITE, 1, center=True)
    # A thin line shows how deep to tap (only in "line" mode; in "bend" mode
    # the depth on screen doesn't matter, the finger bend does).
    if show_line and P.get("tap_mode", "line") == "line":
        py = int((kb.top + P["press_depth"]) * h)
        cv2.line(img, (int(kb.left * w), py), (int(kb.right * w), py), (200, 200, 200), 1, cv2.LINE_AA)


def save_melody(events, instrument):
    """Write the melody to data/melodies/<time>.json. Returns (file, data)."""
    folder = path(CFG["logging"]["melodies_dir"])
    os.makedirs(folder, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    data = {"id": stamp, "created": datetime.now().isoformat(timespec="seconds"),
            "instrument": instrument, "events": events,
            "title": "", "mood": "", "chords": [], "comment": ""}
    f = os.path.join(folder, stamp + ".json")
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    return f, data


def run(cap, hand_tracker):
    notes = note_range(P["lowest_note"], P["highest_note"], P.get("black_keys", True))
    kb = Keyboard(notes, P["keyboard_top"], P["keyboard_bottom"],
                  P.get("keyboard_left", 0.02), P.get("keyboard_right", 0.98))
    bend = None
    if P.get("tap_mode", "line") == "bend":
        bend = {"press": P["bend_press"], "release": P["bend_release"], "adapt": P["bend_adapt"]}
    taps = TapDetector(kb, P["press_depth"], P["release_depth"], P["min_repeat_ms"] / 1000,
                       P.get("thumb_extra_depth", 0.0), P.get("one_note_per_hand_ms", 0) / 1000,
                       bend, P.get("warmup_s", 0.0))
    pinch = PinchDetector(kb, P["pinch_close_m"], P["pinch_open_m"], P["min_repeat_ms"] / 1000,
                          P.get("warmup_s", 0.0))
    smooth = g.Smoother(P["smoothing"])
    smooth_bend = g.Smoother(P["smoothing"])
    instrument = P["instrument"] if P["instrument"] in INSTRUMENTS else "piano"
    player = Player(notes, instrument)
    mirror = CFG["camera"]["mirror"]

    flash = {}                 # key -> time it was last hit (for the glow)
    played = []                # every note this session
    recording, rec_start, rec = False, 0.0, []
    last_rec = []              # the last finished recording
    playback = None            # (start time, events) while playing back
    saved = []                 # melodies saved this session
    guess_from = 0             # G guesses from the notes played after this index
    fps, last_frame = 0.0, None   # frames per second (shown at the top; more light = higher)
    # How you play. F switches: pinch -> all 10 fingers tap -> index fingers tap.
    MODES = ["pinch", "all", "index"]
    MODE_NAMES = {"pinch": "pinch", "all": "10 fingers", "index": "index fingers"}
    mode = P.get("start_mode", "pinch")
    if mode not in MODES:
        mode = "pinch"
    dark_since = None          # when the camera started sending only black pictures
    message, message_until = "", 0.0
    t_start = time.monotonic()
    # Tuning help: with CRESCENDO_DEBUG=1, write every frame's finger numbers
    # (position + bend, no images) to data/debug_fingers.csv.
    debug = None
    if os.getenv("CRESCENDO_DEBUG"):
        os.makedirs(path("data"), exist_ok=True)
        debug = open(path("data", "debug_fingers.csv"), "w", encoding="utf-8")
        debug.write("t,finger,x,y,bend_or_gap,relaxed,played\n")

    def say(msg, secs=4):
        nonlocal message, message_until
        message, message_until = msg, time.monotonic() + secs

    def name_melody(fpath, data):
        info = recap.melody_info([e["note"] for e in data["events"]])
        data.update(info)
        with open(fpath, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        say(f'AI: "{info["title"]}" - {info["mood"]} - chords {" ".join(info["chords"])}', 10)

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        now = time.monotonic()
        # A webcam that another app is using (or that is covered) sends black
        # pictures. Remember since when, to show a hint instead of a black screen.
        if frame.mean() < 8:
            dark_since = dark_since or now
        else:
            dark_since = None
        result = hand_tracker.detect(frame)      # detect before mirroring
        if mirror:
            frame = cv2.flip(frame, 1)
        frame = g.scale_for_display(frame, CFG["camera"].get("display_height"))
        h, w = frame.shape[:2]

        # 1) For every visible fingertip: smoothed position (0..1) and how
        #    much the finger is bent (fingertip below its own knuckle).
        fingers = {}           # tap modes: (hand, fingertip) -> (x, y, bend)
        pinches = {}           # pinch mode: hand -> (x, y, gap) of the pinch point
        pinch_tips = {}        # pinch mode: hand -> (thumb tip, index tip) in 0..1, for drawing
        labels = g.hand_labels(result.hand_landmarks, result.handedness, mirror)
        worlds = getattr(result, "hand_world_landmarks", None) or [None] * len(labels)
        for hand_lms, world, label in zip(result.hand_landmarks, worlds, labels):
            def screen(lm):
                return (1 - lm.x if mirror else lm.x), lm.y
            if mode == "pinch":
                (tx, ty), (ix, iy) = screen(hand_lms[4]), screen(hand_lms[8])
                px, py = smooth((label, "pinch"), (tx + ix) / 2, (ty + iy) / 2)
                pinches[label] = (px, py, g.pinch_gap(world, hand_lms, w, h))
                pinch_tips[label] = ((tx, ty), (ix, iy))
            else:
                size = g.hand_size(hand_lms, w, h)
                for tip in (P["all_fingertips"] if mode == "all" else P["fingertips"]):
                    x, y = screen(hand_lms[tip])
                    sx, sy = smooth((label, tip), x, y)
                    knuckle = hand_lms[g.KNUCKLE[tip]]
                    b, _ = smooth_bend((label, tip), (hand_lms[tip].y - knuckle.y) / size, 0)
                    fingers[(label, tip)] = (sx, sy, b)
            # Hand skeleton in soft grey, so the keys and fingertips stand out.
            g.draw_hand(frame, g.to_pixels(hand_lms, w, h, mirror=mirror),
                        line_color=(150, 150, 150), dot_color=(110, 110, 110))
        smooth.forget_except(set(fingers) | {(hand, "pinch") for hand in pinches})
        smooth_bend.forget_except(fingers)

        # 2) Turn the hand movement into key presses and play them.
        detector = pinch if mode == "pinch" else taps
        new_keys = pinch.update(pinches, now) if mode == "pinch" else taps.update(fingers, now)
        if debug:
            for hand, (x, y, gap) in pinches.items():
                playing = hand in pinch.down and pinch.last_press.get(hand) == now
                debug.write(f"{now - t_start:.3f},{hand}-pinch,{x:.4f},{y:.4f},{gap:.4f},,"
                            f"{notes[pinch.down[hand]] if playing else ''}\n")
            for fid, (x, y, b) in fingers.items():
                playing = fid in taps.down and taps.last_press.get(fid) == now
                debug.write(f"{now - t_start:.3f},{fid[0]}{fid[1]},{x:.4f},{y:.4f},{b:.4f},"
                            f"{taps.relaxed.get(fid, b):.4f},{notes[taps.down[fid]] if playing else ''}\n")
        for key in new_keys:
            player.play(notes[key])
            flash[key] = now
            played.append(notes[key])
            if recording:
                rec.append({"t": round(now - rec_start, 3), "note": notes[key]})

        # 3) Play back a recording: play every note whose time has come.
        if playback:
            start, events, i = playback
            while i < len(events) and now - start >= events[i]["t"]:
                k = notes.index(events[i]["note"])
                player.play(events[i]["note"])
                flash[k] = now
                i += 1
            playback = (start, events, i) if i < len(events) else None

        # 4) Draw everything.
        # Light blue = where the note WILL be before you dip: for each hand,
        # the key under its LOWEST finger that is near the keys (that finger
        # is the one most likely to play next). One blue key per hand.
        lowest = {}            # hand -> (y, key)
        for fid, vals in fingers.items():
            x, y = vals[0], vals[1]
            if kb.top - 0.25 < y < kb.bottom and fid not in taps.down:
                k = kb.key_at(x, max(y, kb.top + 0.01))
                if k is not None and y > lowest.get(fid[0], (-1, None))[0]:
                    lowest[fid[0]] = (y, k)
        hover = {k for _, k in lowest.values()}
        # Pinch mode: blue = the key under each open pinch.
        for hand, (x, y, gap) in pinches.items():
            if hand not in pinch.down:
                k = pinch.key_for(x, y)
                if k is not None:
                    hover.add(k)
        draw_keyboard(frame, kb, detector.held_keys(), flash, now, hover, show_line=mode != "pinch")

        # Pinch: a line from thumb to index tip. Gold = open, green = closing
        # (almost playing), red = pinched and playing.
        for hand, ((tx, ty), (ix, iy)) in pinch_tips.items():
            px, py, gap = pinches[hand]
            if hand in pinch.down:
                colour = ui.RED
            elif gap < pinch.open:
                colour = ui.GREEN
            else:
                colour = ui.GOLD
            a, b, c = (int(tx * w), int(ty * h)), (int(ix * w), int(iy * h)), (int(px * w), int(py * h))
            cv2.line(frame, a, b, (0, 0, 0), 6, cv2.LINE_AA)
            cv2.line(frame, a, b, colour, 3, cv2.LINE_AA)
            cv2.circle(frame, c, 12, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.circle(frame, c, 12, colour, 2, cv2.LINE_AA)
            cv2.circle(frame, c, 5, colour, -1, cv2.LINE_AA)

        # Fingertips: gold dot = hovering, red = this finger is playing.
        for fid, vals in fingers.items():
            x, y = vals[0], vals[1]
            colour = ui.RED if taps.is_pressing(fid, vals) else ui.GOLD
            c = (int(x * w), int(y * h))
            cv2.circle(frame, c, 12, (0, 0, 0), 4, cv2.LINE_AA)
            cv2.circle(frame, c, 12, colour, 2, cv2.LINE_AA)
            cv2.circle(frame, c, 5, colour, -1, cv2.LINE_AA)

        # The note you just played, big above the keyboard (fades after 0.8 s).
        if flash:
            k_last = max(flash, key=flash.get)
            if now - flash[k_last] < 0.8:
                ui.text(frame, notes[k_last], (w // 2, int(kb.top * h) - 18), 1.6, ui.GOLD, 3, center=True)

        # Top bar: name + sound on the left, notes + speed on the right.
        fps = 0.9 * fps + 0.1 / max(now - last_frame, 1e-3) if last_frame else 0.0
        last_frame = now
        ui.panel(frame, 0, 0, w, 46, 0.6)
        ui.text(frame, "AIR PIANO", (15, 31), 0.8, ui.GOLD, 2)
        ui.text(frame, f"sound: {player.instrument}", (175, 31), 0.6, ui.WHITE, 1)
        ui.text(frame, f"{MODE_NAMES[mode]}   notes: {len(played)}   {fps:.0f} fps",
                (w - 15, 31), 0.6, ui.GREY, 1, right=True)

        # Bottom bar: the keyboard controls.
        ui.panel(frame, 0, h - 34, w, h, 0.6)
        ui.text(frame, "R record   P play   S save   G guess song   F mode   I sound   Q end",
                (w // 2, h - 11), 0.55, ui.GREY, 1, center=True)

        if recording:   # red dot in the middle of the top bar
            cv2.circle(frame, (w // 2 - 50, 24), 9, (0, 0, 255), -1)
            ui.text(frame, f"REC {now - rec_start:4.1f}s", (w // 2 - 34, 31), 0.65, ui.RED, 2)
        if message and now < message_until:
            lines = textwrap.wrap(message, 75)[:3]   # wrap long messages, max 3 lines
            ui.panel(frame, 0, 48, w, 60 + 26 * len(lines), 0.55)
            for n, line in enumerate(lines):
                ui.text(frame, line, (15, 74 + 26 * n), 0.6, ui.WHITE, 1)
        if dark_since and now - dark_since > 2:
            ui.text(frame, "The camera only shows black.", (w // 2, 150), 0.85, ui.WHITE, 2, center=True)
            ui.text(frame, "Close other apps using the camera (Teams, Zoom, browser,", (w // 2, 190), 0.6, ui.GREY, 1, center=True)
            ui.text(frame, "another Crescendo window) or open the camera cover.", (w // 2, 215), 0.6, ui.GREY, 1, center=True)
        elif not result.hand_landmarks:
            hint = ("Show your hands, then pinch thumb + index on a key" if mode == "pinch"
                    else "Show your hands above the keys")
            ui.text(frame, hint, (w // 2, 170), 0.85, ui.WHITE, 2, center=True)
        cv2.imshow(ui.WINDOW, frame)

        # 5) Keyboard controls.
        k = cv2.waitKey(1) & 0xFF
        if k in (ord("q"), 27) or ui.window_closed():
            break
        if k == ord("i"):
            player.set_instrument(INSTRUMENTS[(INSTRUMENTS.index(player.instrument) + 1) % len(INSTRUMENTS)])
            say(f"Sound: {player.instrument}")
        elif k == ord("f"):
            mode = MODES[(MODES.index(mode) + 1) % len(MODES)]
            taps.down.clear()      # forget held keys from the old mode
            pinch.down.clear()
            say({"pinch": "Pinch mode: move to a key, touch thumb + index to play",
                 "all": "10 fingers: dip a finger into a key (one note per hand at a time)",
                 "index": "Index fingers: dip an index finger into a key"}[mode])
        elif k == ord("r"):
            if not recording:
                recording, rec_start, rec = True, now, []
                say("Recording... play your melody, then press R again")
            else:
                recording = False
                last_rec = rec
                say(f"Recorded {len(rec)} notes. P = play back, S = save")
        elif k == ord("p"):
            if last_rec:
                playback = (now, last_rec, 0)
            else:
                say("Nothing recorded yet: press R, play, press R again")
        elif k == ord("g"):
            # Use the last recording if there is one, otherwise everything
            # played since the last guess (so R is not needed).
            mine = [e["note"] for e in last_rec] if last_rec else played[guess_from:]
            guess_from = len(played)
            name, score = songs.guess(mine)
            if len(mine) < 4:
                say("Play at least 4 notes of a song, then press G")
            elif name:
                say(f"Sounds like: {name} ({score:.0%} match) - here is how it goes...", 12)
                playback = (now + 1.0, songs.events(name), 0)   # starts after 1 s
            else:
                say(f"I don't know that one ({len(mine)} notes). Songs I know: "
                    "Twinkle, Ode to Joy, Mary's Lamb, Jingle Bells, Happy Birthday...", 8)
        elif k == ord("s"):
            if not last_rec:
                say("Record a melody first (R ... R), then press S")
            else:
                fpath, data = save_melody(last_rec, player.instrument)
                saved.append(data)
                last_rec = []
                say("Saved! Asking the AI for a title, mood and chords...", 30)
                threading.Thread(target=name_melody, args=(fpath, data), daemon=True).start()

    if debug:
        debug.close()

    # ---- End of session: summary screen + log the stats.
    duration = round(time.monotonic() - t_start, 1)
    fav = Counter(played).most_common(1)[0][0] if played else ""
    lines = [f"Time played: {duration:.0f} s",
             f"Notes played: {len(played)}" + (f"   (favourite: {fav})" if fav else ""),
             f"Melodies saved: {len(saved)}"]

    def ai_text():
        if not saved:
            return "Save a melody next time (R, play, R, then S) and the AI will give it a title, a mood and chords."
        last = saved[-1]
        if not last["title"]:
            return None   # the AI is still working on it
        return (f'"{last["title"]}"  -  mood: {last["mood"]}\n'
                f'Chords: {" ".join(last["chords"])}\n{last["comment"]}')

    ui.results_screen("Air Piano - session done", lines, ai_text, "Your melody")
    last = saved[-1] if saved else {}
    row = logger.make_row(
        duration_s=duration, notes_played=len(played), favourite_note=fav,
        melodies_saved=len(saved), melody_title=last.get("title", ""),
        melody_mood=last.get("mood", ""), melody_chords=" ".join(last.get("chords", [])),
        recap=last.get("comment", ""))
    logger.log_session(row)
