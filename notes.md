# Notes – working with Claude Code (for the Unit 15 reflection)

## 2026-11-26 – Phase 1: setup + webcam
- Prompt: asked Claude Code to build the Crescendo Duet project from the proposal.
- What it did: created the venv, requirements.txt, folder structure, and a
  Streamlit webcam page using streamlit-webrtc with a MediaPipe Pose overlay.
- Things it caught:
  - The plan lists `opencv-python`, but mediapipe installs
    `opencv-contrib-python`; having both breaks `cv2`, so only one is used.
  - mediapipe 1.x removed the old `mp.solutions` API, so the code uses the
    newer Tasks API (PoseLandmarker) instead of most online tutorials' code.
- Mistakes / things I had to fix:
  - Testing showed missing dots on my hands. Cause: MediaPipe Pose only has
    3 points per hand, and the code hid points with visibility < 0.5.
    Fix: lower threshold for hand points + added Hand Landmarker (21 points
    per hand) as a sidebar toggle - an early start on piano mode.
  - Streamlit was reachable from the whole network by default; limited it to
    localhost in `.streamlit/config.toml`.

## 2026-11-30 – Build the rest of the plan (Days 1-5)
- Prompt: "can u build me this?" + the updated proposal (Air Piano instead
  of a real piano, OpenCV windows instead of Streamlit, n8n + Google Sheet
  instead of SQLite + FastAPI).
- What it did: rebuilt the live part in OpenCV (`main.py` menu), wrote Air
  Piano, Dance mode, LLM recap (local Ollama gemma3:4b), n8n logger, the two
  n8n workflows, the Streamlit history page, README and PLAN.md. Removed the
  old Streamlit webcam page (`app.py`) because the new plan replaced it.
- Things it caught:
  - Air Piano: one tap could play twice because of finger jitter. It used
    two lines (press / release, "hysteresis") plus smoothing, and wrote tests
    that simulate fingertip movements, so the logic is checked without a webcam.
  - Dance: you always react a bit late, so each frame is compared with the
    reference within ±0.5 s instead of the exact same moment.
  - Recording your own reference: its first version kept all frames in memory
    (~1.6 GB for 20 s of HD video); changed to write straight to disk.
- Mistakes / things it fixed itself:
  - When nobody was in front of the camera, the LLM still wrote "you were
    fantastic". Now the app skips the LLM if there is nothing to judge.
    Lesson: LLMs make things up when the input is empty.
  - The dance recap said "everyone" (as if to a class); the prompt now says
    to talk to one dancer as "you".
  - A PowerShell command it used to edit `history.py` broke the emojis
    (wrong text encoding); it noticed and rewrote the file.
- Not tested by Claude Code: the real webcam, the real sound feel, and n8n
  (needs my Google/Gmail accounts). I test those myself.

## 2026-11-30 – Scope change: Air Piano only
- Prompt: "can we only keep the air piano part?"
- What it did: removed Dance mode (pose scoring, reference recording, the pose
  model), the dance recap, and the dance columns in the log, history page and
  weekly n8n email. The webcam test now shows hands only. Tests went from 12
  to 8 (the dance ones were removed) and all pass.
- Why this was easy: the "one file per job" structure from the plan meant
  Dance mode lived mostly in one file (`modes/dance.py`).
