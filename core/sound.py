"""Makes the piano sounds and plays them instantly with pygame.

If you put real samples in assets/sounds/<instrument>/C4.wav ... E5.wav
(or directly in assets/sounds/ for the piano), those are used. Otherwise the
tones are generated with numpy, so the app works without any sound files.
"""

import io
import os
import wave

import numpy as np

from core.config import CFG, path

RATE = 44100
INSTRUMENTS = ["piano", "music_box", "synth"]
NOTE_INDEX = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_freq(note):
    """'A4' -> 440.0 Hz. Every semitone multiplies the pitch by 2^(1/12)."""
    name, octave = note[:-1], int(note[-1])
    semitone = NOTE_INDEX[name[0]] + name.count("#") - name.count("b")
    midi = 12 * (octave + 1) + semitone           # A4 = MIDI note 69
    return 440.0 * 2 ** ((midi - 69) / 12)


def tone(note, instrument="piano"):
    """Generate one note as a float array (-1..1) with numpy."""
    f = note_freq(note)
    if instrument == "synth":
        dur = 0.9
    elif instrument == "music_box":
        dur = 1.4
    else:
        dur = 1.8
    t = np.arange(int(RATE * dur)) / RATE

    if instrument == "piano":
        # A piano string vibrates at the base pitch plus higher "overtones".
        # Higher overtones are quieter and die out faster.
        wave_ = np.zeros_like(t)
        for k in range(1, 8):
            fk = f * k * (1 + 0.0004 * k * k)        # real strings are a bit "stretched"
            wave_ += np.sin(2 * np.pi * fk * t) / k ** 1.4 * np.exp(-t * (1.2 + 0.9 * k))
        attack = np.minimum(1, t / 0.004)
    elif instrument == "music_box":
        # A small metal tine: bright, bell-like partials, quick fade.
        wave_ = (np.sin(2 * np.pi * 2 * f * t) * np.exp(-t * 3.0)
                 + 0.35 * np.sin(2 * np.pi * 2 * f * 2.76 * t) * np.exp(-t * 9.0)
                 + 0.15 * np.sin(2 * np.pi * 2 * f * 5.4 * t) * np.exp(-t * 16.0))
        attack = np.minimum(1, t / 0.002)
    else:
        # Synth: a soft sawtooth (many harmonics) with a simple envelope.
        wave_ = sum(np.sin(2 * np.pi * f * k * t) / k * (0.85 ** k) for k in range(1, 14))
        release = np.clip((dur - t) / 0.25, 0, 1)
        attack = np.minimum(1, t / 0.015) * (0.75 + 0.25 * np.exp(-t * 6)) * release

    wave_ = wave_ * attack
    return 0.22 * wave_ / np.max(np.abs(wave_))   # quiet enough that chords don't clip


def _sample_file(note, instrument):
    for folder in (path("assets", "sounds", instrument),) + (
            (path("assets", "sounds"),) if instrument == "piano" else ()):
        f = os.path.join(folder, f"{note}.wav")
        if os.path.exists(f):
            return f
    return None


class Player:
    """Holds one pygame Sound per key, so a tap plays with no delay."""

    def __init__(self, notes, instrument="piano"):
        import pygame   # imported here so the history page doesn't need pygame
        self.pg = pygame
        if not pygame.mixer.get_init():
            # A small buffer = less time between the tap and the sound.
            pygame.mixer.pre_init(RATE, -16, 2, CFG["sound"]["buffer"])
            pygame.mixer.init()
            pygame.mixer.set_num_channels(32)   # enough for big chords
        self.notes = notes
        self.cache = {}
        self.set_instrument(instrument)

    def _make(self, note, instrument):
        f = _sample_file(note, instrument)
        if f:
            snd = self.pg.mixer.Sound(f)
        else:
            mono = (tone(note, instrument) * 32767).astype(np.int16)
            snd = self.pg.sndarray.make_sound(np.ascontiguousarray(np.column_stack([mono, mono])))
        snd.set_volume(CFG["sound"]["volume"])
        return snd

    def set_instrument(self, instrument):
        self.instrument = instrument
        if instrument not in self.cache:
            self.cache[instrument] = {n: self._make(n, instrument) for n in self.notes}

    def play(self, note):
        self.cache[self.instrument][note].play()


def render_wav(events, instrument="piano"):
    """Mix a recorded melody into WAV bytes (used by the Streamlit page)."""
    if not events:
        return None
    end = max(e["t"] for e in events) + 2.0
    mix = np.zeros(int(RATE * end))
    for e in events:
        w = tone(e["note"], instrument)
        i = int(e["t"] * RATE)
        mix[i:i + len(w)] += w[:len(mix) - i]
    mix = mix / max(1.0, np.max(np.abs(mix)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes((mix * 32767).astype(np.int16).tobytes())
    return buf.getvalue()
