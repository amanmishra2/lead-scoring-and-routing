# Repository Map

## Folders

- `./` (4 files) — I moved the company's CRM from Google Sheets to HubSpot and set up lead scoring, routing rules for three lead
- `hubspot/` (3 files) — -
- `scoring/` (5 files) — -
- `slack/` (2 files) — -
- `tests/` (6 files) — -
- `workflows/` (4 files) — -
- `workflows/src/` (1 files) — -

## Files

- `.gitignore` (11L) — -
- `AGENTS.md` (34L) — AGENTS.md — lead-scoring-and-routing
- `README.md` (186L) — I moved the company's CRM from Google Sheets to HubSpot and set up lead scoring, routing rules for three lead
- `hubspot/properties_schema.json` (170L) — -
- `hubspot/routing_rules_matrix.md` (43L) — Routing rules
- `hubspot/workflow_webhook.json` (31L) — -
- `requirements.txt` (3L) — -
- `scoring/make_synthetic_leads.py` (109L) — Write scoring/synthetic_leads.csv: twelve months of made-up leads for the benchmark scorecard.
- `scoring/model_card.md` (92L) — Model card: the lead score
- `scoring/monthly_check.py` (135L) — Check a lead score against outcomes once a month, and report response times.
- `scoring/synthetic_leads.csv` (7201L) — -
- `scoring/train_scorecard.py` (155L) — Fit a transparent benchmark scorecard per lead type on the synthetic leads.
- `slack/alert_new_lead.json` (41L) — -
- `slack/alert_sla_escalation.json` (46L) — -
- `tests/conftest.py` (60L) — Shared helpers: run the JavaScript routing logic through Node from Python tests.
- `tests/run_logic.mjs` (40L) — Test runner for the routing logic. Reads one JSON request on stdin and prints the results.
- `tests/test_build_and_cli.py` (60L) — The build script and the command lines the README tells you to run.
- `tests/test_contracts.py` (116L) — The files agree with each other: workflow, HubSpot properties, Clay contract, Slack templates.
- `tests/test_routing_and_sla.py` (245L) — Routing rules, the business-hours SLA clock, duplicate events and the patient data boundary.
- `tests/test_scoring.py` (86L) — The benchmark scorecard and the monthly score check, on the synthetic leads.
- `workflows/build_workflow.py` (80L) — Write the sources into the n8n workflow file.
- `workflows/clay_enrichment_schema.json` (69L) — -
- `workflows/lead_routing_and_sla.n8n.json` (578L) — -
- `workflows/settings.example.json` (42L) — -
- `workflows/src/lead_logic.js` (336L) — Routing and SLA logic for the n8n Code node "Decide next step".
