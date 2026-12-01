# 🎹 Crescendo Duet - Air Piano

A piano you play in the air. Ten see-through keys (C4 to E5) are drawn over your
webcam view; MediaPipe tracks your fingertips, and every tap plays a real note.
Several fingers make chords. Record a melody and an LLM gives it a title, a mood
and matching chords - you and the AI, a duet.

Every session is logged to an n8n webhook → Google Sheet, and every Sunday an
n8n agent emails you a weekly summary. A Streamlit page shows your history.

AI-course project (MMI5194 AI Applications, Pforzheim, WS2026), built with Claude Code.

## Setup (Windows, Python 3.11)

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # then fill in what you use
```

The MediaPipe hand model (~8 MB) downloads automatically on first start.

**LLM** (choose in `config.yaml` → `llm: provider`):
- `ollama` (default): install [Ollama](https://ollama.com), then `ollama pull gemma3:4b`. Runs locally, no key.
- `gemini`: put `GEMINI_API_KEY=...` in `.env`.

**n8n**: see [n8n/README.md](n8n/README.md). Without it the app still works and
saves sessions locally in `data/sessions.jsonl`.

## Run

```powershell
.venv\Scripts\python main.py              # menu
.venv\Scripts\python main.py piano        # straight into the Air Piano ("test" = webcam test)
.venv\Scripts\streamlit run history.py    # history page (or press H in the menu)
.venv\Scripts\python tests\test_core.py   # checks that run without a webcam
```

### Controls
Hold your hands above the keys and tap a fingertip down past the thin line.
`R` record on/off · `P` play back · `S` save (AI names it) · `I` change sound
(piano, music box, synth) · `Q` end session.

## How it works

| Part | File | What it does |
| --- | --- | --- |
| Menu | `main.py` | OpenCV window: Air Piano, webcam test, history page |
| Air Piano | `modes/air_piano.py` | Keyboard overlay, tap detection, record/play/save |
| Hands | `core/camera.py`, `core/geometry.py` | Webcam, MediaPipe Hand Landmarker, drawing, smoothing |
| Sound | `core/sound.py` | Generates piano/music box/synth tones with numpy, plays them with pygame |
| AI | `core/recap.py` | Melody title, mood and chords (Ollama or Gemini) |
| Logging | `core/logger.py` | Saves each session locally and POSTs it to n8n |
| History | `history.py` | Streamlit page with stats, a chart and playable melodies |
| Settings | `config.yaml` | Key layout, tap thresholds, sound, LLM choice |

**Tap detection** uses two lines: a fingertip plays its key when it goes below
the *press* line, and it can only play again after it comes back above the
*release* line, a bit higher. This gap (hysteresis) stops one tap from playing twice.
The positions are also smoothed, so a still finger doesn't jitter across a line.

**Your own sounds:** put real samples in `assets/sounds/C4.wav` … `E5.wav` (piano),
or `assets/sounds/music_box/…`, `assets/sounds/synth/…`; they replace the generated tones.

## Tuning

| Problem | Change in `config.yaml` |
| --- | --- |
| Notes play twice | raise `press_depth`, or lower `release_depth` |
| Taps are missed | lower `press_depth` |
| Wrong key | fewer `notes` (wider keys), bright room, plain background |
| Sound is late | `sound: buffer: 256` (raise to 512 only if it crackles) |
| Keys too high/low | `keyboard_top` / `keyboard_bottom` |

## Privacy

Video is processed live and never saved. Only numbers and note names are stored
or sent to the LLM and n8n.
