# Routing rules

What production split each lead type on, and the exact rules this reference version applies. The inputs in the
first table are from the production system. The queue names, the 2-platform threshold and the patient channel
groups are this version's choices, since I can't publish the production queues or reps. All of them live in
[`workflows/settings.example.json`](../workflows/settings.example.json).

## What production routed on

| Lead type | Sources | Routed on |
|---|---|---|
| Therapist | Email marketing, word of mouth, the website, organic campaigns, paid marketing | How many therapy platforms they were listed on, and whether one of them was among the four largest national platforms |
| Patient | The affiliate channel, organic, email, paid ads, the website, referrals | How they entered the funnel |
| Group practice | Outbound email | Always one dedicated sales rep |

## The reference version's rules

Rules are checked top to bottom, and the first match wins. Unless the lead already has an owner, it goes to one
of the queue's owners, picked from a hash of the record ID, so a rerun always picks the same rep.

| # | Lead type | Condition | Queue | Waits for Clay? |
|---|---|---|---|---|
| 1 | Therapist | `on_major_platform` is true | `therapist_major_platform` | Up to 10 minutes |
| 2 | Therapist | `platform_count` ≥ 2 | `therapist_multi_platform` | Up to 10 minutes |
| 3 | Therapist | anything else, including no Clay result | `therapist_few_platforms` | Up to 10 minutes |
| 4 | Patient | entry channel is affiliate or referral | `patient_partner` | Never |
| 5 | Patient | entry channel is paid ads | `patient_paid` | Never |
| 6 | Patient | website, organic, email, or anything else | `patient_direct` | Never |
| 7 | Group practice | always | `group_practice` (the dedicated rep) | Up to 10 minutes |
| 8 | Missing or unknown type | always | `triage` | Never |

Rule 8 means a lead with a missing or wrong `lead_type` still reaches someone instead of being dropped.

## Ownership and the backstop

- **The first alert sets the owner, and nothing later changes it.** If the lead already has an owner (a returning
  contact, say), that owner keeps it and gets the alert.
- **Escalation adds a person and keeps the owner.** After 60 business minutes with no logged outreach, the
  backstop is called in. In production the backstop was the group-practice rep. A group-practice lead's owner is
  that same rep, so here it goes to `backstop_fallback_owner_id` instead.
- **The clock runs in business minutes:** 09:00–17:00, Monday to Friday, in one time zone, minus listed
  holidays. A lead that arrives at 23:00 on Saturday gets its alert straight away. Its 30-minute reminder goes out
  at 09:30 on Monday and its escalation at 10:00.
