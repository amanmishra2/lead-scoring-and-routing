# Model card: the lead score

Two models are described here. The first is the one production used: HubSpot's predictive lead scoring. The
second is an open benchmark scorecard I built for this repo on synthetic data. It shows how I'd check or replace
HubSpot's score. Its weights come from the synthetic data, not from production.

## The production score: HubSpot predictive lead scoring

| | |
|---|---|
| What it is | HubSpot's built-in predictive lead scoring (Marketing Hub or Sales Hub Enterprise). It sets two contact properties: *Likelihood to close*, the chance in percent that the contact becomes a customer within 90 days, and *Contact priority*, which splits contacts into four equal tiers by that score. |
| Who trains it | HubSpot. It learns from the account's own contacts: who became a customer and who didn't. Its weights and training set aren't shown, and the properties can't be edited. |
| Inputs, per HubSpot's docs | Web analytics and conversions, email engagement, logged CRM activity (notes, meetings, days since last contacted), whether a phone number is present, free-mail domains, lifecycle stage, and the associated company's firmographics. |
| What it learned from | The company's historical contacts and deals. That history came from the company database. |
| One model or three? | One model for all contacts in the account, covering therapists, patients and group practices together. Platform count and entry channel also drove the routing rules. |
| What used it | Reps worked their leads in score order. Fit rules, not the score, decided whether a lead was qualified. |
| How it was checked | By me, every week: did the top-scored leads turn out to be the ones that converted? |

What I can't give you: a training sample size, a validation split or an offline lift for this score. HubSpot
doesn't expose them. `monthly_check.py` closes that gap from here on.

## The benchmark scorecard

[`train_scorecard.py`](train_scorecard.py) fits one logistic regression per lead type on
[`synthetic_leads.csv`](synthetic_leads.csv), then converts the weights into scorecard points.

| | Therapists | Patients | Group practices |
|---|---|---|---|
| Features | platform count, on a top-4 platform, has direct contact details, entry channel | entry channel, arrived in business hours | platform count, has direct contact details |
| Not used, on purpose | | Anything clinical or from the intake form. Patient features stay at the level of how and when they arrived. | |

- **Split:** trained on 2026-01 to 2026-08 and tested on 2026-09 and 2026-10. The split is by time, not random,
  because the score is always used on leads that arrive after it was trained.
- **Metrics:** AUC, plus conversion in the top 10% of scores against the overall rate (top-decile lift). Leads
  tied at the cut-off count at their tied group's average, so the order of rows in the file can't change the
  lift.
- **What the numbers mean:** [`make_synthetic_leads.py`](make_synthetic_leads.py) sets every effect, so the
  weights below just recover those planted effects. They show that the pipeline works. They aren't findings about
  real leads.

<!-- results:start -->
Test months 2026-09 and 2026-10, trained on 2026-01 to 2026-08. Synthetic data.

| Lead type | Train n | Test n | Test conversion | AUC | Top-decile conversion | Top-decile lift |
|---|---:|---:|---:|---:|---:|---:|
| therapist | 2198 | 558 | 21.1% | 0.68 | 43.1% | 2.0× |
| patient | 2114 | 504 | 25.6% | 0.65 | 40.4% | 1.6× |
| group_practice | 488 | 138 | 12.3% | 0.61 | 23.3% | 1.9× |

Scorecard points (20 points double the odds of converting):

| Lead type | Feature | Weight (log-odds) | Points |
|---|---|---:|---:|
| therapist | platform_count | +0.36 | +10 |
| therapist | on_major_platform | +0.83 | +24 |
| therapist | has_direct_contact | +0.62 | +18 |
| therapist | channel=word_of_mouth | +0.57 | +17 |
| therapist | channel=website | -0.07 | -2 |
| therapist | channel=organic | -0.02 | +0 |
| therapist | channel=paid_ads | -0.24 | -7 |
| patient | received_in_hours | +0.11 | +3 |
| patient | channel=affiliate | +0.70 | +20 |
| patient | channel=organic | -0.16 | -5 |
| patient | channel=email | +0.04 | +1 |
| patient | channel=paid_ads | -0.59 | -17 |
| patient | channel=referral | +0.51 | +15 |
| group_practice | platform_count | +0.23 | +7 |
| group_practice | has_direct_contact | +0.93 | +27 |
<!-- results:end -->

## The monthly check

[`monthly_check.py`](monthly_check.py) works on any score: HubSpot's *Likelihood to close*, or the benchmark's.
Run it each month on the month that ended 90 days ago, so every lead in it has had time to convert.

| Column | From HubSpot |
|---|---|
| `lead_type` | Lead type |
| `received_month` | Lead received at, as YYYY-MM |
| `score` | Likelihood to close |
| `converted_90d` | 1 if *Date entered Customer* is within 90 days of *Lead received at* |
| `response_business_minutes` | Lead response time (business minutes), written by the n8n workflow |

| Flag | Default | Why |
|---|---|---|
| Top-decile lift under | 1.2× | The score barely separates good leads from the rest |
| PSI over | 0.2 | The score's distribution has moved away from the last six months |
| Response p90 over | 60 business minutes | One lead in ten waited past the escalation point |

A lead type with fewer than 100 leads that month is reported, but its lift isn't judged. On the synthetic data,
the check passes 2026-10 and flags patients in 2026-11 and 2026-12. In those months a planted flood of
low-intent affiliate leads breaks the score: the affiliate channel still scores high, but now converts poorly.
