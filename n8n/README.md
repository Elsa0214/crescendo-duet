# n8n setup (Units 13 + 14)

Two workflows. Import each one in n8n with **⋯ → Import from File**, then fill in
the three things marked below.

```
App ──POST──► [Log session] Webhook → Take body → Google Sheet (adds a row)

Every Sunday ─► [Weekly summary] Read Google Sheet → This week's numbers
                                → LLM writes the email → Gmail sends it
```

## 1. Make the Google Sheet

1. Create a new Google Sheet, e.g. "Crescendo Duet sessions".
2. Rename the first tab to **Sessions**.
3. Put these headers in row 1 (one per column, in this order):

```
session_id  timestamp  duration_s  notes_played  favourite_note  melodies_saved  melody_title  melody_mood  melody_chords  recap
```

## 2. "Log session" workflow (`log_session.json`)

1. Import it. Open **Add row to Google Sheet**:
   - Credential: connect your Google account.
   - Document: paste your sheet's URL (replaces `PASTE_YOUR_GOOGLE_SHEET_URL`).
2. Open **Webhook** and copy the **Production URL**
   (looks like `https://elsa0214.app.n8n.cloud/webhook/crescendo-session`).
   If the **Path** shows a random ID instead of `crescendo-session` (n8n can
   replace it when you paste/import), type `crescendo-session` back in.
3. In the project folder, copy `.env.example` to `.env` and paste it:
   `N8N_WEBHOOK_URL=https://.../webhook/crescendo-session`
4. **Publish / activate** the workflow (a production webhook only works when it's active).
5. Test: play a short Air Piano session and quit. The terminal prints
   `n8n: session sent to Google Sheet` and a new row appears.

## 3. "Weekly summary" workflow (`weekly_summary.json`)

1. Import it.
2. **Read sessions**: same Google credential + your sheet URL.
3. **Google Gemini Chat Model**: on n8n cloud you can pick **Gateway credits**
   (n8n's free AI credits, no key needed); otherwise connect a Gemini
   credential (API key from aistudio.google.com). Any other chat model node works too: delete this one
   and attach e.g. an OpenAI or Ollama chat model to **Write the summary**.
4. **Send email**: connect Gmail and replace `PUT_YOUR_EMAIL_HERE` with your address.
5. Click **Execute workflow** to test it now (that's the "manual trigger" for
   the demo). The email should arrive within a minute.
6. Activate it, and it runs by itself every Sunday at 18:00.

## How it works (for the presentation)

- **Schedule Trigger** starts the workflow once a week.
- **Google Sheets (read)** gets every logged session.
- **Code node** keeps only the last 7 days and adds the numbers up
  (sessions, minutes, notes played, favourite notes, melody titles and chords).
- **Basic LLM Chain + Gemini** turns those numbers into a friendly email.
  Only the numbers are sent, never video.
- **Gmail** sends it.

If you change a workflow in n8n, export it again (**⋯ → Download**) and
replace the file here, so the repo has the latest version.
