# AGENTS.md — lead-scoring-and-routing

Lead scoring, routing and Slack SLA escalation, rebuilt as a working reference version in n8n (the concept
started in n8n and moved to HubSpot workflows in production). Runs on synthetic data. Read `README.md` first
(what is production fact vs reference choice); `MAP.md` indexes the files.

## Verify

```bash
python3 -m pytest -q
```

Needs Python 3.11+ and Node.js 18+ (the tests run the exact JavaScript embedded in the n8n workflow). After
editing `workflows/src/lead_logic.js`, `workflows/settings.example.json` or `slack/*.json`, rebuild the workflow
with `python3 workflows/build_workflow.py`; a test fails if you forget.

## Rules

- **The user approves every word that goes public, and every push.** Do not commit or push without explicit user
  approval. Public text needs the user's sign-off first.
- **Never read or print secrets or personal data.** No `.env`, `.env.*`, credentials, tokens or keys. Keep keys
  and IDs as placeholders. Never add real patient, therapist, practice or rep data.
- **Patient leads need stricter handling:** n8n reads only the properties in `n8n_reads` (never a name, email,
  phone number or free text); Slack alerts never carry a name.
- **Every number in public text needs a source.** Use only numbers already stated and sourced in `README.md`.
- **No personal or employer details in public text:** the employer stays "a two-sided mental-health marketplace".
- Keep changes scoped to this repo. Move obsolete files to a backup; never permanently delete. Dates are
  YYYY-MM-DD.

## Layout

- `workflows/` — importable n8n workflow, its Code-node JavaScript, Clay schema and settings.
- `hubspot/` — custom properties schema and routing rules matrix.
- `slack/` — Block Kit messages. `scoring/` — model card and benchmark scripts. `tests/` — pytest suite.
