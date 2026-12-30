# Lead scoring and routing: from a Google Sheet to HubSpot and Slack

I migrated the CRM for a two-sided mental-health marketplace from Google Sheets to HubSpot, then built statistical lead scoring, multi-type routing, Slack SLA escalations (30-minute reminder, 60-minute backstop), and a Clay enrichment waterfall. Initial concept design was done in **n8n** and then migrated to **HubSpot workflows** once proven so production was not affected during testing.

> **Production vs. this repo:** Production ran inside company HubSpot, Clay, and Slack accounts and cannot be exported. This repo holds a working reference rebuild in n8n (December 2026, built with Claude Code) with the workflow, HubSpot property schema, Clay contract, Slack Block Kit templates, an open logistic-regression benchmark scorecard, and **72 pytest tests** on synthetic data.

## Results at a glance

| Metric | Result | How it was measured |
|---|---|---|
| **Average lead response time** | **-15 working hours** | Average time from lead create date to first outreach in HubSpot timestamps, before vs. after go-live (working hours) |
| **MQL throughput** | **+34%** | After deploying the Clay + Claude Code enrichment waterfall with multi-source validation and HubSpot deduplication |
| **SLA escalation cadence** | **30m / 60m** | Rep reminded in Slack at 30 business minutes; backstop rep stepped in at 60 business minutes |

## What's in this repo

| Path | What it is | Production or reference |
|---|---|---|
| [`workflows/lead_routing_and_sla.n8n.json`](workflows/lead_routing_and_sla.n8n.json) | Importable n8n workflow: webhook, 5-minute sweep, routing, Slack, HubSpot write-back | Reference (keys and IDs are placeholders) |
| [`workflows/src/lead_logic.js`](workflows/src/lead_logic.js) | Routing and SLA logic embedded in the workflow's Code node | Reference |
| [`workflows/clay_enrichment_schema.json`](workflows/clay_enrichment_schema.json) | Clay table columns and HubSpot write-back contract | Reference (generic providers) |
| [`hubspot/properties_schema.json`](hubspot/properties_schema.json) | Custom contact properties and the fields n8n is allowed to read | Reference |
| [`hubspot/routing_rules_matrix.md`](hubspot/routing_rules_matrix.md) | Routing rules, row by row | Production inputs; reference thresholds and queues |
| [`slack/`](slack/) | Block Kit messages: new lead, 30-minute reminder, 60-minute escalation | Reference |
| [`scoring/model_card.md`](scoring/model_card.md) | Production score, benchmark scorecard, and monthly drift check | Both, explicitly labeled |
| [`tests/`](tests/) | 72 pytest tests executing the exact JavaScript embedded in the n8n workflow | Reference |

## The problem

This was my first project at the company. Leads lived in Google Sheets with no automated routing or SLA alerts, creating a growing backlog that delayed first outreach by hours. Moving every lead into HubSpot gave the team one queue, automated assignment, and measurable response times.

## How it works

```mermaid
flowchart TD
    A["New lead: therapist, patient or group practice"] --> B["HubSpot"]
    C["Clay: platforms and contact details<br>(therapists and group practices only)"] --> B
    S["HubSpot predictive score"] -.-> B
    B --> E["Route and alert<br>(HubSpot workflows in production,<br>n8n in this repo)"]
    E --> F["Slack alert to the lead's rep"]
    F --> G{"First outreach<br>within 30 minutes?"}
    G -->|Yes| K["Done"]
    G -->|No| H["Remind the rep"]
    H --> I{"Within an hour?"}
    I -->|Yes| K
    I -->|No| J["Backstop rep steps in;<br>the lead stays with its rep"]
```

1. **Three lead types:** Therapists (email, word of mouth, website, organic, paid), patients (affiliate channel, organic, email, paid ads, website, referrals), and group practices (outbound email for billing/admin services).
2. **HubSpot CRM:** Held every lead after migrating off Google Sheets; new leads and inbound messages flowed through the same routing and alerts.
3. **Clay enrichment:** Built with Claude Code to find listed therapy platforms and contact details for therapists and group practices, running a multi-source validation waterfall and deduplicating against HubSpot.
4. **Statistical scoring:** HubSpot's predictive lead scoring ordered each rep's queue (see below).
5. **Routing:** Therapists routed by platform count and presence on the four largest national therapy platforms; patients routed by entry channel; group practices went to one dedicated rep ([routing matrix](hubspot/routing_rules_matrix.md)).
6. **Slack alerts & escalation:** Immediate Slack alert to the assigned rep, reminder at 30 business minutes, and backstop escalation to the group-practice rep at 60 business minutes (original rep retained ownership).
7. **Safe rollout:** Initial concept design was built in n8n and migrated to HubSpot workflows once proven so testing never touched production.

In this reference build, every webhook and 5-minute sweep re-reads the HubSpot record and calls one pure function, `decide()`, which advances a forward-only SLA stage (`alerted` → `reminded` → `escalated` → `contacted`) so duplicate events are idempotent.

## The score

Production used **HubSpot's predictive lead scoring**—a built-in statistical likelihood-to-close model trained on historical contacts and deals from the company database.

Fit rules decided qualification (e.g., completed patient matching survey, therapist licensed in a served state, target-size practice). Qualification was a single handoff stage, so MQL and SQL were synonymous here; the score set rep working order rather than gating qualification. Every week I checked whether top-scored leads were the ones converting.

Because HubSpot does not expose training splits, feature weights, or offline lift—and trains one shared model across all three lead types—this repo includes an open benchmark: one **logistic-regression scorecard per lead type** with an out-of-time test, plus a monthly health check (`monthly_check.py`) that reports top-decile lift, score drift (PSI), and p50/p90 response time in business minutes on any score, HubSpot's included. Details are in [`scoring/model_card.md`](scoring/model_card.md).

## Patient data boundaries

Patients are seeking mental-health care, so their leads require stricter handling than therapist or practice leads. In production, Clay only enriched therapists and group practices—no patient lead went to Clay.

This reference version keeps names and contact details inside HubSpot, enforced by tests:
- n8n reads only properties in `n8n_reads` (lead type, entry channel, platform data, score, owner, SLA stage, timestamps)—never name, email, phone, or free text.
- Slack alerts include only the HubSpot link, lead type, source, and score (never a name), with link unfurling disabled.
- Unknown values map to `"Other"` and are never echoed to Slack; successful workflow executions store no payload data.
- Because a record ID next to `"patient"` can still link to an individual, run n8n self-hosted or under a BAA before routing live patient leads.

## Edge cases handled

| Case | Reference behavior |
|---|---|
| **After-hours / weekend lead** (e.g., Sat 23:00) | Alert fires immediately; 30m reminder fires Monday 09:30, escalation at 10:00 (holidays & DST tested) |
| **Duplicate or out-of-order webhooks** | `Remove Duplicates` node + forward-only SLA stage on the HubSpot record |
| **Clay enrichment lag** | Therapists and practices wait up to 10 minutes for Clay, then route without it (wait counts toward SLA) |
| **Mid-run Slack or HubSpot failure** | Stage writes only after Slack accepts the message; the next 5-minute sweep retries unsaved leads |
| **Historical imports** | Only new leads get `lead_received_at`, so backfills never trigger alerts |
| **Missing source or fit data** | Unknown type → triage queue; unknown patient channel → direct-patient queue; missing Clay → few-platforms queue |
| **Backstop rep owns the waiting lead** | Escalates to a secondary backstop rep |

## Where people stay in the loop

- **Weekly score checks:** Manual verification that top-scored leads converted (quantified monthly via `monthly_check.py`).
- **Journey reviews:** Sharp drops in conversion or response rate triggered a manual funnel review.
- **Human outreach:** Automation routed, alerted, and escalated; reps made first contact.

## Run it

Needs Python 3.11+ and Node.js 18+.

```bash
pip install -r requirements.txt
python3 -m pytest -q
python3 scoring/train_scorecard.py --export-scores scored.csv
python3 scoring/monthly_check.py scored.csv --month 2026-12
```

After editing `workflows/src/lead_logic.js`, `workflows/settings.example.json`, or `slack/*.json`, run `python3 workflows/build_workflow.py` to rebuild the n8n JSON (a test fails if out of sync). To import into n8n 2.x, add your HubSpot private app token, Slack bot token, and webhook header key, replace placeholder IDs in `SETTINGS`, and create the properties in `hubspot/properties_schema.json`.

## What I'd change next

- **Automate score-check logging:** Replace manual weekly checks with `monthly_check.py` to track lift and PSI drift continuously.
- **Codify anomaly thresholds:** Define explicit conversion/response-rate drop thresholds that fire a Slack alert automatically.
- **Rotate the backstop:** Spread 60-minute escalation coverage across reps instead of relying on the single group-practice rep.

## Stack

HubSpot · Slack · Clay · Claude Code · n8n (initial concept & this reference build) · Google Sheets (migrated from)

## Related

- [Affiliate profile agent](https://github.com/amanmishra2/affiliate-profile-agent): weekly human-gated optimization loop for 120 therapist directory profiles (a major patient lead source).
- [GTM Content Engine](https://github.com/amanmishra2/gtm-content-engine): competitive intelligence and governed member-newsletter pipeline.
- [GTM Brain](https://github.com/amanmishra2/gtm-brain): governed GTM context repository and HIPAA-safe intelligence blueprint.
