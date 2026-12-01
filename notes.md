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

## 2026-12-01 – Git, GitHub and n8n setup
- Prompt: "can u do it all for me?"
- What it did: installed Git, made the first commit and the public GitHub
  repo, created the Google Sheet, imported both n8n workflows, wrote `.env`,
  sent a test session (row appeared in the sheet) and ran the weekly
  workflow once (test email arrived), then published both workflows.
- What I still had to do myself: sign in to n8n and click "Allow" for Google
  Sheets and Gmail. Claude Code is not allowed to type passwords or grant
  account access for me - that's a good safety rule.
- Problems it hit and fixed:
  - The first `git push` failed ("terminal prompts disabled") because its
    shell can't show a login prompt; it retried with the browser login.
  - The webhook returned 404: pasting the workflow into n8n had replaced the
    path with a random ID. Fixed by setting the path back.
  - Typing the headers into the sheet put them all in cell A1, so n8n made
    its own header row. It deleted the extra column.
- Privacy choice: the repo keeps placeholders for the sheet URL and email;
  the real values only live in n8n and in `.env` (which Git ignores).
- Lesson (n8n): the LLM email happily praised the test row "Test from Claude
  (delete me)" as a real melody - again, it can't tell test data from real.

## 2026-12-01 – First live webcam tests (tuning)
- Test 1 (32 s, 35 notes): worked, but "the keyboard is too big to play".
  Fix: keyboard now uses the middle 60% of the width and is shorter
  (new `keyboard_left` / `keyboard_right` in config.yaml).
- Test 2 (136 s, 117 notes): the session never reached the Google Sheet.
  Cause: the upload runs in a background thread, and closing the window ended
  the program before it finished. Fix: `logger.wait_for_uploads()` before
  quitting. A bug the fake-camera tests could not find.
- "Sometimes it plays a key although I didn't press": every fingertip counts,
  so a sagging thumb or resting finger played notes. Fix: deeper press line,
  bigger gap between press/release lines, and fingertip circles turn red when
  a finger is low enough to play, so you can see which finger caused it.
- Test 3 (24 s, 5 notes) + "the thumb is not working": I had switched the
  thumb off and the line was now too deep. Fix: thumb back on with its own,
  slightly deeper line (`thumb_extra_depth`), press line halfway between.
  New test `test_thumb_needs_deeper_tap` (9 tests pass).
- Test 4 (55 s, 88 notes): much better.
- Lesson: the numbers that feel right can only be found by playing; each
  change was one small step, tested live, then adjusted again.
- "The keyboard is still too big": now the middle 40% of the width, 20% tall.
- New feature from my idea while testing: "can I play a piece and it tells me
  what it is / gives me the sound?" -> G key + `core/songs.py`. It compares my
  notes with 8 public-domain songs using difflib (similarity 0..1), also by
  the steps between notes so a song started on another key is still found,
  then plays the real version on the keys. Chose this over asking the LLM,
  because a small local model is bad at recognising tunes from note names.
  New test `test_song_guess` (10 tests pass). Test 5: 56 s, 137 notes.
- "I play one note but it detects several": the fingers next to the tapping
  finger dip along (normal anatomy), and on the smaller keyboard each one is
  over a different key. Fix: one note per hand per tap - only the deepest
  finger of a hand plays; the hand's other fingers are ignored for 150 ms and
  until lifted (`one_note_per_hand_ms`). Two-hand chords still work.
  New test `test_one_note_per_hand` (11 tests pass). Test 6: 230 s, 208 notes
  (0.9 notes/s instead of 2.4 before -> far fewer accidental notes).
- Debug log (numbers only) showed the real problem: the app ran at only
  7-10 frames/s. The webcam gives just 10 fps at 1280x720. Fixes: camera at
  640x480 (15 fps, 30 in good light) shown scaled up, and a background thread
  that reads the camera while the app works on the previous frame.
- Tried "bend" detection (finger bending at the knuckle instead of the
  fingertip's height). At 7 fps it missed real taps (nothing for 110 s).
- Honest conclusion: a webcam in the air can't feel like a real piano (no
  touch feedback, slow camera, fingers hide behind each other). I chose a
  reliable "pointer style": only the two index fingers play, like mallets.
- "Too few keys / need black keys / bigger": 2 octaves C4-C6 with 10 black
  keys in the real piano layout, keyboard 84% wide. New test test_black_keys
  (my first two versions of that test had wrong expected values; the code was
  right - checking the test itself matters too).
- UI polish: light-blue key = where the note WILL play before you dip, big
  note name after each tap, clean top/bottom bars, soft grey hand skeleton.
  Found + fixed by rendering previews: hints overlapped the title after the
  camera change, and outlined text had "ghost" letters (a thicker black
  stroke spaces letters wider) - now the outline is drawn with shifted copies.
  14 tests pass.
- "Only one finger can play": MediaPipe sometimes labels BOTH hands "Right",
  so both index fingers got the same name and overwrote each other. Fix: with
  two hands, name them by position on screen (`geometry.hand_labels`). Test
  `test_hand_labels` + a fake-camera run with two "Right" hands (both play).
  15 tests pass.
- "Can I have five fingers from each hand?": yes - all 10 fingers again, now
  with the faster camera, the hand-label fix and one note per hand at a time.
  F switches live between 10 fingers and index-only, so the more reliable
  mode is one key away. Blue preview = lowest finger of each hand. Checked
  with a fake-camera run (whole hand dropped into the keys -> only 1 note).
- "The camera is all black": two copies of the app were running (Claude Code
  started a new one while the old window was still open), and Windows gives
  the webcam to only one program. Fixes: only one copy can run (a local port
  works as a lock), and if the camera sends only black for 2 s the screen
  explains why (other app using the camera / camera cover closed).
- "Is there a better way to fix the problem?": the root problem is that one
  webcam can't judge how deep a finger goes in the air, and there is no
  touch feedback. New default: PINCH TO PLAY - move the hand so the blue key
  is the one you want, touch thumb + index together = note (PinchDetector).
  The gap uses MediaPipe's 3D world landmarks in metres, so it doesn't depend
  on distance to the camera or hand angle. F cycles pinch / 10 fingers /
  index fingers. Tests test_pinch + test_pinch_gap; fake-camera previews of
  open / pinched / mode switch. 17 tests pass.
