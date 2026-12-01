"""Guess which well-known song you played, and play the real version back.

How the guess works (no AI needed):
  1. Every song below is a list of notes.
  2. We compare your notes with the start of each song using difflib, which
     gives a similarity from 0 (nothing alike) to 1 (identical). A few wrong
     or extra notes only lower the score a bit.
  3. We also compare the STEPS between notes (up 2 keys, down 1 key, ...), so
     the song is still found if you started it on a different key.
  4. The best song wins if its score is high enough.

Songs are written as note names; "-" after a note means it is held twice as
long (only used for playback). All songs fit on the keyboard (C4-C6) and are
old public-domain tunes.
"""

from difflib import SequenceMatcher

NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def semitone(note):
    """'C4' -> 48, 'C#4' -> 49 ... (one number per piano key, black keys too)."""
    return int(note[-1]) * 12 + NAMES.index(note[:-1])

SONGS = {
    "Twinkle Twinkle Little Star":
        "C4 C4 G4 G4 A4 A4 G4- F4 F4 E4 E4 D4 D4 C4- "
        "G4 G4 F4 F4 E4 E4 D4- G4 G4 F4 F4 E4 E4 D4- "
        "C4 C4 G4 G4 A4 A4 G4- F4 F4 E4 E4 D4 D4 C4-",
    "Ode to Joy (Beethoven)":
        "E4 E4 F4 G4 G4 F4 E4 D4 C4 C4 D4 E4 E4- D4 D4- "
        "E4 E4 F4 G4 G4 F4 E4 D4 C4 C4 D4 E4 D4- C4 C4-",
    "Mary Had a Little Lamb":
        "E4 D4 C4 D4 E4 E4 E4- D4 D4 D4- E4 G4 G4- "
        "E4 D4 C4 D4 E4 E4 E4 E4 D4 D4 E4 D4 C4-",
    "Jingle Bells":
        "E4 E4 E4- E4 E4 E4- E4 G4 C4 D4 E4- "
        "F4 F4 F4 F4 F4 E4 E4 E4 E4 D4 D4 E4 D4- G4-",
    "Happy Birthday":
        "G4 G4 A4- G4- C5- B4- G4 G4 A4- G4- D5- C5-",
    "Frere Jacques":
        "C4 D4 E4 C4 C4 D4 E4 C4 E4 F4 G4- E4 F4 G4- "
        "G4 A4 G4 F4 E4 C4 G4 A4 G4 F4 E4 C4",
    "Hot Cross Buns":
        "E4 D4 C4- E4 D4 C4- C4 C4 C4 C4 D4 D4 D4 D4 E4 D4 C4-",
    "London Bridge":
        "G4 A4 G4 F4 E4 F4 G4- D4 E4 F4- E4 F4 G4- "
        "G4 A4 G4 F4 E4 F4 G4- D4- G4- E4 C4-",
}

MIN_SCORE = 0.6     # below this we say "I don't know this one"
BEAT = 0.4          # seconds per normal note when playing a song back


def parse(song):
    """'C4 G4-' -> [('C4', 1), ('G4', 2)]  (note, length in beats)"""
    out = []
    for tok in song.split():
        out.append((tok.rstrip("-"), 2 if tok.endswith("-") else 1))
    return out


def steps(notes):
    """The jumps between notes, in semitones (piano keys): C4 E4 D4 -> [4, -2]."""
    idx = [semitone(n) for n in notes]
    return [b - a for a, b in zip(idx, idx[1:])]


def similarity(played, song_notes):
    """0..1: how much `played` looks like the beginning of the song."""
    n = len(played)
    best = 0.0
    # You may have played the first few notes or the whole song, so try
    # song beginnings of about your length.
    for length in range(max(3, n - 3), n + 4):
        part = song_notes[:length]
        by_notes = SequenceMatcher(None, played, part).ratio()
        by_steps = SequenceMatcher(None, steps(played), steps(part)).ratio()
        best = max(best, by_notes, by_steps)
    return best


def guess(played):
    """Returns (song name, score) of the best match, or (None, score)."""
    if len(played) < 4:
        return None, 0.0
    scores = {name: similarity(played, [n for n, _ in parse(s)]) for name, s in SONGS.items()}
    name = max(scores, key=scores.get)
    return (name if scores[name] >= MIN_SCORE else None), scores[name]


def events(name, phrase_notes=None):
    """The song as timed events [{'t': seconds, 'note': 'C4'}, ...] for playback."""
    t, out = 0.0, []
    for note, beats in parse(SONGS[name])[:phrase_notes]:
        out.append({"t": round(t, 3), "note": note})
        t += beats * BEAT
    return out
