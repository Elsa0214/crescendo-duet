"""Crescendo Duet - history page (Streamlit).

Run:   .venv\\Scripts\\streamlit run history.py
(or press H in the main menu)

Shows past Air Piano sessions from data/sessions.jsonl and the saved
melodies, which you can listen to right here.
"""

import glob
import json
import os

import pandas as pd
import streamlit as st

from core.config import CFG, path
from core.logger import load_sessions
from core.sound import render_wav

st.set_page_config(page_title="Crescendo Duet - History", page_icon="🎹", layout="wide")
st.title("🎹 Crescendo Duet - History")

df = pd.DataFrame(load_sessions())

if df.empty:
    st.info("No sessions yet. Play the Air Piano once, then come back.")
else:
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("timestamp", ascending=False)
    for col in ("duration_s", "notes_played", "melodies_saved"):
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    week = df[df["timestamp"] >= pd.Timestamp.now() - pd.Timedelta(days=7)]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Sessions this week", len(week))
    c2.metric("Minutes played (week)", round(week["duration_s"].sum() / 60, 1))
    c3.metric("Notes played (all time)", int(df["notes_played"].sum()))
    c4.metric("Melodies saved (all time)", int(df["melodies_saved"].sum()))

    st.subheader("Notes per session")
    st.bar_chart(df.sort_values("timestamp").set_index("timestamp")["notes_played"])
    st.dataframe(
        df[["timestamp", "duration_s", "notes_played", "favourite_note",
            "melodies_saved", "melody_title", "melody_mood", "melody_chords"]],
        hide_index=True, width="stretch")

st.header("🎼 Saved melodies")
files = sorted(glob.glob(os.path.join(path(CFG["logging"]["melodies_dir"]), "*.json")), reverse=True)
if not files:
    st.write("No melodies yet. In Air Piano press R, play, press R, then S.")
for f in files:
    with open(f, encoding="utf-8") as fh:
        m = json.load(fh)
    title = m.get("title") or "Untitled melody"
    with st.expander(f"{title}  ·  {m.get('created', '')[:16].replace('T', ' ')}"):
        st.write(f"**Mood:** {m.get('mood') or '-'}  ·  **Chords:** {' '.join(m.get('chords', [])) or '-'}"
                 f"  ·  **Sound:** {m.get('instrument', 'piano')}")
        if m.get("comment"):
            st.caption(m["comment"])
        st.code(" ".join(e["note"] for e in m.get("events", [])) or "(empty)")
        wav = render_wav(m.get("events", []), m.get("instrument", "piano"))
        if wav:
            st.audio(wav, format="audio/wav")

st.caption("Only numbers and note names are stored. No video or images are ever saved.")
