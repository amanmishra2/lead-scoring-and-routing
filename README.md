# Lead scoring and routing: from a Google Sheet to HubSpot and Slack

> A system I built at a two-sided mental-health marketplace. Initial concept design was done in n8n and then
> migrated to HubSpot workflows once proven, so production was not affected during testing. Production ran in the
> company's HubSpot, Clay and Slack accounts, and I can't export it. This repo holds a working reference version
> in n8n, the tool the concept started in, which I rebuilt in December 2026 with Claude Code. It includes the
> workflow, the HubSpot properties, the Clay contract, the Slack messages, a benchmark score and tests, all
> running on synthetic data. Each section below says which parts are production facts and which are the
> reference version's choices.

I moved the company's CRM from Google Sheets to HubSpot. On top of it I set up lead scoring, routing rules for
three lead types, Slack alerts that escalate when a lead waits, and Clay enrichment. A rep was reminded at 30
minutes, and a second rep stepped in at an hour. Average lead response time fell by 15 working hours.

## Summary

- I moved the company's CRM from Google Sheets to HubSpot and set up lead scoring, routing rules for three lead
  types, Slack alerts that escalate when a lead waits, and Clay enrichment.
- A rep was reminded at 30 minutes, and a second rep stepped in at an hour. Average lead response time fell by 15
  working hours.
- This repo holds a working reference version in n8n with the workflow, HubSpot properties, Clay contract, Slack
  messages, a benchmark score and 72 pytest tests, all running on synthetic data.

## What's in this repo

| Path | What it is | Production or reference |
|---|---|---|
| [`workflows/lead_routing_and_sla.n8n.json`](workflows/lead_routing_and_sla.n8n.json) | Importable n8n workflow: webhook, 5-minute sweep, routing, Slack, HubSpot write-back | Reference. Keys and IDs are placeholders. |
| [`workflows/src/lead_logic.js`](workflows/src/lead_logic.js) | The routing and SLA logic inside the workflow's Code node | Reference |
| [`workflows/clay_enrichment_schema.json`](workflows/clay_enrichment_schema.json) | Clay table columns and what Clay writes back to HubSpot | Reference. Providers are generic. |
| [`hubspot/properties_schema.json`](hubspot/properties_schema.json) | Custom contact properties, plus the fields n8n is allowed to read | Reference |
| [`hubspot/routing_rules_matrix.md`](hubspot/routing_rules_matrix.md) | The routing rules, row by row | Inputs from production; thresholds and queues from the reference |
| [`slack/`](slack/) | Block Kit messages: new lead, 30-minute reminder, 60-minute escalation | Reference |
| [`scoring/model_card.md`](scoring/model_card.md) | The production score, the benchmark scorecard and the monthly check | Both, labeled |
| [`tests/`](tests/) | 72 pytest tests. They run the exact JavaScript embedded in the n8n file. | |

## The problem

This was my first project at the company. Leads lived in Google Sheets, and because of the backlog a new lead
could wait up to two business days for a first response.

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

1. **Lead types.** Therapists came from email marketing, word of mouth, the website, organic campaigns and paid
   marketing. Patients came from the affiliate channel, organic, email, paid ads, the website and referrals.
   Group practices came from outbound email. They were a separate business line: billing and admin services for
   therapists and practices.
2. **HubSpot** held every lead after the migration. New leads and their inbound messages went through the same
   routing and alerts.
3. **Clay** found the platforms each therapist or practice was listed on, plus their contact details, and wrote
   both into HubSpot. It ran a waterfall across several data sources, checked results against more than one
   source, and skipped people the team had already contacted.
4. **The score** came from HubSpot's predictive lead scoring (see below).
5. **Routing.** Therapists were routed by how many platforms they were on and whether one was among the four
   largest national therapy platforms. Patients were routed by how they entered the funnel. Group practices
   always went to one dedicated sales rep. [The matrix](hubspot/routing_rules_matrix.md) has the reference
   version's exact rules.
6. **The Slack alert** went to the lead's rep.
7. **Escalation.** With no first outreach after 30 minutes, the rep got a reminder. After an hour, the
   group-practice rep stepped in to help clear the backlog, and the lead stayed with its original rep.
8. **Concept first.** I built the flow in n8n first and moved it into HubSpot workflows once it was proven, so
   testing didn't affect production.

In the reference version, each webhook event and each 5-minute sweep re-reads the HubSpot record and calls one
pure function, `decide()`. The function returns the single next step for that lead. The SLA stage is saved on
the record and only moves forward (alerted, reminded, escalated, contacted), so a repeated event finds nothing
left to do.

## The score

Production used HubSpot's predictive lead scoring, HubSpot's built-in likelihood-to-close score, trained on the
company's historical contacts and deals. That history came from the company database.

Fit rules decided whether a lead was qualified: a patient who finished the matching survey, a therapist licensed
in a state the company served, a practice of the target size. Qualifying was a single stage, the handoff to a
rep, so an MQL and an SQL were the same thing here. The score didn't decide who qualified. It set the order in
which reps worked their leads. Every week I checked whether the top-scored leads were the ones that converted.

What I can't publish is a training size, a validation split or a lift figure. HubSpot doesn't show its weights
or training set, and its score is one model for the whole account, across all three lead types. So this repo
adds an open benchmark: one logistic-regression scorecard per lead type with an out-of-time test, and a monthly
check that works on any score, HubSpot's included. The check reports top-decile lift, score drift (PSI) and
response-time p50 and p90 for each lead type. Both run on synthetic data. The
[model card](scoring/model_card.md) has the details.

## Patient data

Patients are people looking for mental-health care, so their leads need stricter handling than therapist or
practice leads. In production, Clay only enriched therapists and group practices, so no patient lead went to
Clay.

The reference version keeps names and contact details in HubSpot, and the tests check it:
- n8n requests only the properties listed in `n8n_reads`: lead type, entry channel, platform data, score, owner,
  SLA stage and timestamps. Never a name, email, phone number or free text.
- A Slack alert carries a link to the HubSpot record, the lead type, source and score. Never a name.
- Unknown values show as "Other" and are never copied into Slack.
- Slack messages turn off link unfurling.
- The workflow doesn't store data from successful runs.

A record ID next to "patient" can still point to a person, so run n8n self-hosted or under a BAA before patient
leads flow through it.

## Edge cases

| Case | What the reference version does |
|---|---|
| A lead arrives at 23:00 on Saturday | Alert at once. Reminder at 09:30 Monday, escalation at 10:00. Holidays and daylight-saving changes are handled and tested. |
| HubSpot sends the same event twice, or out of order | A Remove Duplicates node, then the forward-only stage on the record. Events carry only an ID, so order doesn't matter. |
| Clay hasn't finished | Therapists and practices wait up to 10 minutes for Clay, then route without it. The wait counts toward the SLA. |
| Slack or HubSpot fails mid-run | The stage is saved only after Slack accepts the message. The next sweep retries anything unsaved, so a failure can repeat an alert but can't lose a lead. |
| Imported records | Only new leads get `lead_received_at`, so a backfill never sets off alerts. |
| Missing source or fit data | In production, some of these leads went to the wrong rep or to none. Here a lead with no known type goes to a triage queue, a patient with no known channel goes to the direct-patient queue, and a therapist with no Clay result goes to the few-platforms queue. Every lead gets an owner. |
| The group-practice rep owns the lead that's waiting | Escalation goes to a second backstop. |

**The migration.** I moved the leads from Google Sheets into HubSpot, so every new lead landed there.

## Results

- **Lead response time down 15 hours.** This is the average time from a lead's create date to its first
  outreach, counted in working hours and measured from HubSpot timestamps, before and after go-live. The
  reference version stores each lead's response time in business minutes, and `monthly_check.py` reports p50
  and p90.
- **MQL throughput up 34% after the Clay enrichment.**

## Where people stay in the loop

- **Score checks.** Every week I checked whether the top-scored leads were the ones that converted. The monthly
  check gives that a number.
- **Journey reviews.** When conversion or lead response rates dropped sharply, the user journey was reviewed to
  find the bottleneck.
- **Reps make the outreach.** The workflows routed, alerted and escalated, but people made the first contact.

## Stack

HubSpot · Slack · Clay · Claude Code · n8n (the concept, and this reference version) · Google Sheets (before)

I built the Clay enrichment pipeline with Claude Code, and used it again to build this reference version.

## Run it

Needs Python 3.11+ and Node.js 18+.

```bash
pip install -r requirements.txt
python3 -m pytest -q
python3 scoring/train_scorecard.py --export-scores scored.csv
python3 scoring/monthly_check.py scored.csv --month 2026-12
```

After editing `workflows/src/lead_logic.js`, `workflows/settings.example.json` or `slack/*.json`, run
`python3 workflows/build_workflow.py` to rebuild the workflow file. A test fails if you forget. To use the
workflow, import it into n8n 2.x. Then add the HubSpot private app token, the Slack bot token and the webhook
header key it names, replace the placeholder IDs in `SETTINGS`, and create the properties in
`hubspot/properties_schema.json`.

## What I'd change

- **Record what the score checks find.** The weekly checks that the top-scored leads converted were done by hand.
  I'd compare scores with the leads that actually converted every month, record the lift and flag drift. That's
  `monthly_check.py`.
- **Make "a sharp drop" a rule.** The user-journey review ran when conversion or lead response rates fell
  sharply. I'd write down the threshold and post a Slack alert when a rate crosses it.
- **Share the backstop.** After 1 hour, help came from the group-practice sales rep, who also handled every
  group-practice lead. I'd rotate that role across reps so the backstop doesn't depend on a single person.

## Related

- [Affiliate profile agent](https://github.com/amanmishra2/affiliate-profile-agent): the weekly profile-testing
  loop on the affiliate channel, a source of patient leads.
- [GTM Brain](https://github.com/amanmishra2/gtm-brain): a later system that gave Marketing, Sales and CX one
  reviewed set of facts, with its own rules for patient data.
