# UnRegret Pilot Checklist (18+ Small Pilot)

Use this checklist before inviting your first 5–15 adult pilot testers so consent, Google OAuth Testing limits, safety expectations, and success signals stay clean and low-friction.

---

## 1. Before Inviting Testers
- [ ] **Health & TLS:** Open `https://<your-domain>/health/` (`200 OK`) and `https://<your-domain>/privacy/` to confirm HTTPS, static CSS/fonts, and the Privacy Policy load cleanly.
- [ ] **Core smoke flow (without AI/Gmail flags or with live keys):**
  - Sign in (`Google Sign-In` or local email/password/dev setup depending on pilot host settings).
  - Complete `/onboarding/` including the mandatory **18+ confirmation** (`is_adult_confirmed`).
  - Add 1–2 real or sample commitments in `/ledger/`, submit a quick check-in (`Yes (+1)` / `Mixed (0)` / `No (-1)`), and verify `/reports/` renders normally.
  - Check `/settings/export.json` downloads valid JSON and `Settings -> Delete everything` works cleanly on a disposable test account.
- [ ] **Scheduler active:** Confirm `run_scheduled_jobs` runs every **15 minutes** (host cron or `POST /notifications/cron/` with `SCHEDULER_TOKEN`) and Brevo SMTP delivers reminder digests outside quiet hours when email reminders are enabled.

---

## 2. Consent & Tester Expectations (Adults 18+ Only)
Share this plain-language summary with each pilot tester before sending the invite link:
1. **Adults 18+ only:** UnRegret requires explicit 18+ confirmation on onboarding before saving tracking preferences or connecting Gmail.
2. **Pilot stage notice:** You are testing an early release hosted on free-tier infrastructure; export your JSON backup from `/settings/` anytime, and never share banking passwords (UnRegret never connects to bank accounts or payment processors).
3. **Optional Gmail access:** Connecting Gmail is completely optional. You can test the entire app using manual entry or receipt text paste without granting Gmail access. If you connect Gmail, UnRegret only requests **read-only (`gmail.readonly`)** access to find subscription/receipt patterns, stores at most a short 200-character snippet when queued, never sends/deletes/modifies mail, and lets you disconnect and delete all data in one click.
4. **Optional AI phrasing & paste helper:** When `AI_ENABLED=true`, pasted receipt snippets (with emails, phone numbers, card/account numbers, and street addresses redacted first) and brief check-in phrasing may be processed by Groq without using external chat memory or financial advice. When off, built-in rules handle everything deterministically.
5. **Non-judgmental guidance boundary:** UnRegret helps you reflect on what feels worth keeping — it does not give regulated financial, investment, tax, or legal advice.

---

## 3. Managing Testers Under Google OAuth "Testing" Mode
While Google Cloud OAuth Consent Screen stays in **Testing** publishing status (no formal Google Workspace audit needed for an initial pilot):
- **Add exact tester Gmail addresses:** Open Google Cloud Console -> **Google Auth platform -> Audience -> Test users -> + Add users** and add each pilot tester's Google email (Google caps Testing apps at **100 test users**).
- **Expect the 7-day token expiry rule:** Google automatically expires OAuth tokens granted by Testing-mode apps after **7 days**. Let testers know:
  - Sign-In only asks them to pick their Google account again after 7 days.
  - If they connected optional Gmail read-only sync, UnRegret detects expired credentials gracefully and adds a calm **Reconnect Gmail** prompt in `/notifications/` and `/settings/`.
- **Manual fallback testers:** Testers who prefer not to share a Gmail account (or test without Gmail OAuth) can create/use manual commitments and email-paste (`AI` or rule fallback) right away with `GMAIL_ENABLED=false` or simply skipping `/gmail/connect/`.

---

## 4. What to Observe & Measure During a 2–4 Week Pilot
Focus on lightweight behavioral outcomes and friction logs (never inspect private email content or share raw user logs):

| Signal | Target / Question to Watch | Where to Check |
| --- | --- | --- |
| **Onboarding completion** | Can a new 18+ tester complete onboarding and add their first commitment in under 2 minutes without confusion? | Qualitative tester feedback + onboarding UX |
| **Check-in habit & fatigue** | What share of delivered check-ins (`Yes` / `Mixed` / `No` / `Skip`) get completed? Do `Ask me less`, quiet hours, and cool-downs prevent nagging? | Aggregate tester check-in reflections |
| **Worth-it vs. regret clarity** | Did the **Worth-it score**, regret-window alerts (`30/14/7/1` days), and monthly `/reports/` highlight at least one forgotten or low-value commitment? | `/reports/` + short weekly tester poll |
| **Actions taken** | How many unwanted subscriptions did pilot users intentionally **Pause**, **Downgrade**, or **Cancel** (without feeling pressured or shamed)? | Self-reported end-of-pilot count |
| **Tone & safety check** | Did every reminder, empty state, and note feel like a calm, supportive older sibling (never pushy, scolding, or preachy)? | Direct 3-question tester survey |
| **Technical reliability** | Any `500` errors, broken mobile layout at `360px`, CSP console errors, slow page wakes, or missed quiet-hour emails? | Host logs (IDs/counts only, zero PII) |

---

## 5. Pilot Feedback Template (3 Questions to Send Testers After Week 1)
1. *What felt calming or genuinely helpful about checking in on your commitments?*
2. *Did anything feel confusing, repetitive, slow, or weirdly worded on your phone or laptop?*
3. *Did UnRegret help you notice or make a clear decision (`Renew`, `Downgrade`, `Pause`, or `Cancel`) on at least one subscription or bill?*
