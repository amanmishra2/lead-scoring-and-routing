# Lead scoring and routing: from a Google Sheet to HubSpot, n8n and Slack

> A write-up of a system I built at a two-sided mental-health marketplace. It ran inside company systems, so the code isn't public.

I moved the company's CRM (customer relationship management system) from Google Sheets to HubSpot. On top of it I built a lead score, routing rules for three lead types, Slack alerts that escalate when a lead waits, and Clay enrichment. The result: lead response time down 15 hours.

## The problem

This was my first project at the company. Leads lived in Google Sheets. Because of the backlog, reps could take up to 2 business days (15–16 hours) to respond to a new lead.

## How it works

```mermaid
flowchart TD
    A["Leads: three lead types"] --> B["HubSpot (migrated from Google Sheets)"]
    C["Clay enrichment: platforms, contact details"] --> B
    B --> D["Lead score from historical data"]
    D --> E["Routing rules (n8n)"]
    E --> F["Slack alert to the assigned rep"]
    F --> G{"First outreach within 30 minutes?"}
    G -->|No| H["Notify the rep again"]
    H --> I{"Response within 1 hour?"}
    I -->|No| J["Group-practice rep steps in; lead stays with its rep"]
```

1. **The lead types.** Leads came in as three lead types, each from its own sources:
   - **Therapists:** email marketing, word of mouth, the website, organic campaigns and paid marketing.
   - **Patients:** the affiliate channel, organic, email, paid ads, the website and referrals.
   - **Group practices:** outbound email. They were a separate business line: billing and admin services for therapists and for private and group practices.
2. **HubSpot.** I migrated the leads from Google Sheets, so every new lead landed in HubSpot.
3. **Clay enrichment.** For therapists and group practices, Clay found the platforms they were on and their contact details, and pushed both into HubSpot.
4. **The score.** HubSpot scored leads with a statistical model built from historical data in the company database.
5. **The routing rules.** A webhook sent each new lead to n8n, which applied the rules:
   - therapists by how many platforms they were on, and whether they were on the four largest national therapy platforms;
   - patients by how they entered the funnel;
   - group practices to one dedicated sales rep.
6. **The alert.** n8n posted each new lead to its rep in Slack.
7. **The escalation.** If the rep hadn't made first outreach within 30 minutes, n8n notified them again. After 1 hour with no response, the group-practice sales rep stepped in to help clear the backlog. The lead stayed with the original rep.

## Where people stay in the loop

- **Score checks.** The score's rankings were checked by hand: were the right leads first?
- **Journey reviews.** When conversion or lead response rates dropped sharply, the user journey was reviewed to find the bottleneck.
- **A person as the backstop.** Reps made the first outreach. When a lead waited too long, the escalation brought in another rep to help, and the lead stayed with its original rep.

## Results

- **Lead response time down 15 hours.**
- **MQL (marketing-qualified lead) throughput up 34%**, from the Clay enrichment.

## Stack

HubSpot · n8n · Slack · Clay · Claude Code · Google Sheets (before)

## What I'd change

- **Check the score against outcomes on a schedule.** The checks that the score ranked the right leads first were manual. I'd compare scores with the leads that actually converted, every month, and flag drift.
- **Make "a sharp drop" a rule.** The user-journey review ran when conversion or lead response rates fell sharply. I'd write down the threshold and have n8n post a Slack alert when a rate crosses it.
- **Share the backstop.** After 1 hour, help came from the group-practice sales rep, who also handled every group-practice lead. I'd rotate that role across reps so the backstop doesn't depend on a single person.

## Related

- [Affiliate profile agent](https://github.com/amanmishra2/affiliate-profile-agent): the write-up on the affiliate channel, a source of patient leads.
