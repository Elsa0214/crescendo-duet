"""Air Piano: see-through keys over the webcam; tap down with a fingertip to play.

How a tap works (the "two lines" trick, called hysteresis):
  - Each fingertip is "up" until it goes BELOW the press line -> the key under
    it plays once, and the finger is now "down".
  - It must come back ABOVE the release line (a bit higher) before it can play
    again. The gap between the two lines stops one tap from playing twice.

Keys: R = record on/off, P = play back, S = save melody (AI names it),
      G = guess the song you played and play the real version,
      I = change instrument, Q or Esc = end session.
"""

import json
import os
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


class Keyboard:
    """Where the keys are. Everything is in 0..1 image coordinates."""

    def __init__(self, notes, top, bottom, left=0.02, right=0.98):
        self.notes, self.top, self.bottom = notes, top, bottom
        self.left, self.right = left, right
        self.key_w = (right - left) / len(notes)

    def key_at(self, x):
        """Index of the key under x, or None if x is outside the keyboard."""
        if not (self.left <= x < self.right):
            return None
        return min(int((x - self.left) / self.key_w), len(self.notes) - 1)

    def rect_px(self, i, w, h):
        x0 = int((self.left + i * self.key_w) * w)
        x1 = int((self.left + (i + 1) * self.key_w) * w)
        return x0, int(self.top * h), x1, int(self.bottom * h)


class TapDetector:
    """Turns fingertip positions into key presses (see the top of this file)."""

    THUMB = 4   # MediaPipe landmark number of the thumb tip

    def __init__(self, keyboard, press_depth, release_depth, min_repeat_s, thumb_extra=0.0,
                 hand_lock_s=0.0):
        self.kb = keyboard
        self.press_y = keyboard.top + press_depth
        self.release_y = keyboard.top + release_depth
        self.thumb_extra = thumb_extra
        self.min_repeat = min_repeat_s
        # One note per hand per tap: when one finger plays, the other fingers
        # of the SAME hand can't play for this long (they just dipped along).
        # 0 = off (every finger is free, allows one-hand chords).
        self.hand_lock = hand_lock_s
        self.down = {}         # finger -> key index it is holding (None = ignored)
        self.last_press = {}   # finger -> time of its last press
        self.hand_last = {}    # hand ("Left"/"Right") -> time it last played

    def lines_for(self, fid):
        """(press line, release line) for one finger. fid = (hand, landmark).
        The thumb's lines are lower, because it naturally hangs lower."""
        extra = self.thumb_extra if fid[1] == self.THUMB else 0.0
        return self.press_y + extra, self.release_y + extra

    def update(self, fingers, now):
        """fingers: {finger_id: (x, y)}. Returns the key indexes pressed now."""
        # 1) Find fingers that just went below their press line ("candidates").
        candidates = {}        # hand -> [(how deep, finger, key), ...]
        for fid, (x, y) in fingers.items():
            press_y, release_y = self.lines_for(fid)
            if fid in self.down:
                if y < release_y:               # lifted above the release line
                    del self.down[fid]
                continue
            too_soon = now - self.last_press.get(fid, -1e9) < self.min_repeat
            in_keys = press_y < y < self.kb.bottom + 0.05
            key = self.kb.key_at(x)
            if in_keys and key is not None and not too_soon:
                candidates.setdefault(fid[0], []).append((y - press_y, fid, key))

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
        return pressed

    def held_keys(self):
        return {k for k in self.down.values() if k is not None}


def draw_keyboard(img, kb, held, flash, now):
    h, w = img.shape[:2]
    overlay = img.copy()
    for i, note in enumerate(kb.notes):
        x0, y0, x1, y1 = kb.rect_px(i, w, h)
        lit = i in held or now - flash.get(i, -1) < 0.25
        cv2.rectangle(overlay, (x0 + 2, y0), (x1 - 2, y1), ui.GOLD if lit else (245, 245, 245), -1)
    a = P["key_opacity"]
    cv2.addWeighted(overlay, a, img, 1 - a, 0, img)
    for i, note in enumerate(kb.notes):
        x0, y0, x1, y1 = kb.rect_px(i, w, h)
        cv2.rectangle(img, (x0 + 2, y0), (x1 - 2, y1), (40, 40, 40), 2)
        ui.text(img, note, ((x0 + x1) // 2, y1 - 15), 0.7, ui.WHITE, 2, center=True)
    # A thin line shows how deep to tap.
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
    notes = P["notes"]
    kb = Keyboard(notes, P["keyboard_top"], P["keyboard_bottom"],
                  P.get("keyboard_left", 0.02), P.get("keyboard_right", 0.98))
    taps = TapDetector(kb, P["press_depth"], P["release_depth"], P["min_repeat_ms"] / 1000,
                       P.get("thumb_extra_depth", 0.0), P.get("one_note_per_hand_ms", 0) / 1000)
    smooth = g.Smoother(P["smoothing"])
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
    message, message_until = "", 0.0
    t_start = time.monotonic()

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
        result = hand_tracker.detect(frame)      # detect before mirroring
        if mirror:
            frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]

        # 1) Collect smoothed fingertip positions (0..1) for every visible hand.
        fingers = {}
        for hand_lms, handed in zip(result.hand_landmarks, result.handedness):
            label = handed[0].category_name     # "Left" or "Right"
            for tip in P["fingertips"]:
                lm = hand_lms[tip]
                x = 1 - lm.x if mirror else lm.x
                fingers[(label, tip)] = smooth((label, tip), x, lm.y)
            g.draw_hand(frame, g.to_pixels(hand_lms, w, h, mirror=mirror))
        smooth.forget_except(fingers)

        # 2) Turn fingertip movement into key presses and play them.
        for key in taps.update(fingers, now):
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
        draw_keyboard(frame, kb, taps.held_keys(), flash, now)
        # Fingertip circles: red = below the press line (this finger is
        # "pressing"), gold = above it. Helps you see which finger plays.
        for fid, (x, y) in fingers.items():
            colour = ui.RED if y > taps.lines_for(fid)[0] else ui.GOLD
            cv2.circle(frame, (int(x * w), int(y * h)), 9, colour, 2, cv2.LINE_AA)
        ui.panel(frame, 0, 0, w, 50, 0.55)
        ui.text(frame, f"AIR PIANO  |  sound: {player.instrument}  |  notes: {len(played)}",
                (15, 33), 0.75, ui.GOLD)
        ui.text(frame, "R record  P play  S save  G guess song  I sound  Q end", (w - 640, 33), 0.6, ui.GREY, 1)
        if recording:
            cv2.circle(frame, (w - 40, 85), 12, (0, 0, 255), -1)
            ui.text(frame, f"REC {now - rec_start:4.1f}s", (w - 175, 93), 0.7, ui.RED)
        if not result.hand_landmarks:
            ui.text(frame, "Show your hands above the keys", (w // 2, 110), 0.9, ui.WHITE, 2, center=True)
        if message and now < message_until:
            ui.panel(frame, 0, 55, w, 100, 0.5)
            ui.text(frame, message, (15, 87), 0.7, ui.WHITE, 1)
        cv2.imshow(ui.WINDOW, frame)

        # 5) Keyboard controls.
        k = cv2.waitKey(1) & 0xFF
        if k in (ord("q"), 27) or ui.window_closed():
            break
        if k == ord("i"):
            player.set_instrument(INSTRUMENTS[(INSTRUMENTS.index(player.instrument) + 1) % len(INSTRUMENTS)])
            say(f"Sound: {player.instrument}")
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
