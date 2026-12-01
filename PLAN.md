# Crescendo Duet (Air Piano) - checklist

Claude Code ticks these off. Scope: Air Piano only (Dance mode dropped 2026-11-30).

## Setup + live hand tracking
- [x] venv, requirements, folder structure, config.yaml
- [x] Webcam in an OpenCV window with hand skeletons (menu → [2])
- [x] Install Git, create the GitHub repo, first commit (github.com/Elsa0214/crescendo-duet, 2026-12-01)

## Air Piano
- [x] 10 see-through keys C4-E5 over the webcam
- [x] Tap detection (press/release lines, smoothing, no double notes)
- [x] Notes with pygame (generated piano, music box, synth), chords
- [x] Record / play back / save melodies
- [ ] Test live and tune `press_depth` / `release_depth`  ← you

## AI + n8n
- [x] Melody title, mood and chords (Ollama gemma3:4b, or Gemini)
- [x] POST each session to N8N_WEBHOOK_URL (+ local data/sessions.jsonl)
- [x] n8n/log_session.json and n8n/weekly_summary.json (Schedule → Sheet → Code → LLM → Gmail)
- [x] Make the Google Sheet, import both workflows, put the webhook URL in .env, test
      (2026-12-01: test row reached the sheet; test weekly email sent; both published)

## History page
- [x] Streamlit history page (history.py) with playable melodies

## Deliverables
- [x] README with setup instructions
- [ ] Screenshots in README, demo video, project page, report, slides  ← you

## Stretch goals
- [ ] Desk version (paper keyboard, camera looking down)
- [ ] AI Duet (LLM answers your phrase with its own melody on the keys)
