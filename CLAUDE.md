# Crescendo Duet (Air Piano)

University AI-course project: an **Air Piano**. See-through keys over the
webcam; MediaPipe tracks fingertips, a tap plays a note with pygame. Saved
melodies get a title/mood/chords from an LLM. Sessions → n8n webhook →
Google Sheet → weekly n8n email. Streamlit is only the history page.
Dance mode from the proposal was dropped on 2026-11-30 (Air Piano only).
Checklist: `PLAN.md`. Prompt log for the Unit 15 reflection: `notes.md`.

**This is a university project; explain the code you write in simple terms.**
Build one small step at a time; each step must end in something runnable.

## Setup / run
- Python 3.11, venv in `.venv` (Windows, PowerShell). Git installed 2026-12-01;
  repo https://github.com/Elsa0214/crescendo-duet (public, branch main).
- Install: `.venv\Scripts\python -m pip install -r requirements.txt`
- Run: `.venv\Scripts\python main.py` (menu) · `streamlit run history.py`
- Tests (no webcam needed): `.venv\Scripts\python tests\test_core.py`

## Conventions
- MediaPipe **Tasks API** only (`mediapipe.tasks.python.vision`); the old
  `mp.solutions` API is removed in mediapipe 1.x. The hand tracker runs in
  VIDEO mode with rising timestamps (`core/camera.py`).
- Do not add `opencv-python` to requirements: mediapipe already installs
  `opencv-contrib-python`, and both together break `cv2`.
- Detect on the original frame, then mirror the image and landmark x for display.
- Live view is an OpenCV window (fast, low audio latency), not Streamlit.
- One file per job: `modes/air_piano.py`, `core/` (camera, geometry, sound,
  recap, logger, ui, config, models). Thresholds go in `config.yaml`.
- Never store webcam video or images; only numbers and note names.
- Secrets in `.env` (`GEMINI_API_KEY`, `N8N_WEBHOOK_URL`); see `.env.example`.
- LLM default is local Ollama `gemma3:4b`; `llm.provider: gemini` switches.

## Status
- [x] Menu, webcam test, Air Piano, melody AI, logger, n8n workflows,
      history page (tested with a fake camera)
- [x] Git/GitHub, n8n workflows imported + published + tested (2026-12-01)
- [ ] Live tests with a real webcam + tuning, deliverables
