"""LLM call: a title, mood and matching chords for a saved melody.

Only note names are sent to the LLM, never images or video.
The provider is set in config.yaml: "ollama" (runs locally) or "gemini".
"""

import json
import os
import re

import requests

from core.config import CFG

LLM = CFG["llm"]


def ask_llm(prompt, want_json=False):
    """Send a prompt to the chosen LLM and return its text answer."""
    if LLM["provider"] == "gemini":
        from google import genai
        from google.genai import types
        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise RuntimeError("GEMINI_API_KEY is missing in .env")
        client = genai.Client(api_key=key)
        config = types.GenerateContentConfig(
            response_mime_type="application/json" if want_json else "text/plain")
        resp = client.models.generate_content(
            model=LLM["gemini_model"], contents=prompt, config=config)
        return resp.text

    # Ollama: a local server on this laptop (install from ollama.com).
    body = {"model": LLM["ollama_model"], "prompt": prompt, "stream": False}
    if want_json:
        body["format"] = "json"
    r = requests.post(LLM["ollama_url"].rstrip("/") + "/api/generate",
                      json=body, timeout=LLM["timeout"])
    r.raise_for_status()
    return r.json()["response"]


def _parse_json(s):
    """LLMs sometimes wrap JSON in ``` fences or extra words; dig it out."""
    m = re.search(r"\{.*\}", s, re.S)
    return json.loads(m.group(0) if m else s)


def melody_info(notes):
    """Title, mood and matching chords for a melody (list of note names)."""
    prompt = (
        "You are a friendly music teacher. Here is a short melody played on a "
        "10-key air piano (C4 to E5), in order:\n"
        f"{' '.join(notes)}\n\n"
        "Reply with JSON only, in this exact shape: "
        '{"title": "a creative 2-5 word title", "mood": "one or two words", '
        '"chords": ["C", "G", "Am", "F"], "comment": "one short encouraging sentence"}. '
        "Pick 3-6 simple chords that fit the melody. If it is a known tune, name it in the comment."
    )
    try:
        info = _parse_json(ask_llm(prompt, want_json=True))
        chords = info.get("chords", [])
        if isinstance(chords, str):
            chords = [c.strip() for c in chords.replace(",", " ").split()]
        return {"title": str(info.get("title", "Untitled melody")),
                "mood": str(info.get("mood", "")),
                "chords": [str(c) for c in chords][:8],
                "comment": str(info.get("comment", ""))}
    except Exception as e:
        print("LLM melody info failed:", e)
        return {"title": "Untitled melody", "mood": "unknown", "chords": [],
                "comment": "(The AI was not reachable, so no title this time.)"}
