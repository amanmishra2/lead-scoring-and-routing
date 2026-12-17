"""Write scoring/synthetic_leads.csv: twelve months of made-up leads for the benchmark scorecard.

Every effect below is invented in this file. A model trained on this data can only find these
numbers again; it says nothing about real therapists, patients or practices. There is one planted
event: from 2026-11 a new affiliate partner sends far more patient leads, and they convert far
less. scoring/monthly_check.py should flag it.

    python3 scoring/make_synthetic_leads.py
"""

import csv
import math
import random
from pathlib import Path

SEED = 20261208
MONTHS = [f"2026-{m:02d}" for m in range(1, 13)]
LEADS_PER_MONTH = 600
DRIFT_FROM = "2026-11"
OUT = Path(__file__).with_name("synthetic_leads.csv")
COLUMNS = [
    "lead_id",
    "received_month",
    "lead_type",
    "entry_channel",
    "platform_count",
    "on_major_platform",
    "has_direct_contact",
    "received_in_hours",
    "converted_90d",
    "response_business_minutes",
]

TYPE_MIX = {"therapist": 0.45, "patient": 0.45, "group_practice": 0.10}
CHANNEL_MIX = {
    "therapist": {"email": 0.25, "word_of_mouth": 0.15, "website": 0.25, "organic": 0.20, "paid_ads": 0.15},
    "patient": {"affiliate": 0.30, "organic": 0.15, "email": 0.10, "paid_ads": 0.20, "website": 0.15, "referral": 0.10},
    "group_practice": {"outbound_email": 1.0},
}
DRIFT_PATIENT_MIX = {"affiliate": 0.60, "organic": 0.08, "email": 0.05, "paid_ads": 0.12, "website": 0.08, "referral": 0.07}

# Log-odds of converting within 90 days. Invented.
BASE_LOG_ODDS = {"therapist": -3.0, "patient": -1.8, "group_practice": -2.8}
PLATFORM_EFFECT = {"therapist": 0.35, "group_practice": 0.25}
MAJOR_PLATFORM_EFFECT = 0.9
DIRECT_CONTACT_EFFECT = {"therapist": 0.6, "group_practice": 1.0}
IN_HOURS_EFFECT = 0.3
CHANNEL_EFFECT = {
    "therapist": {"word_of_mouth": 0.7, "paid_ads": -0.4},
    "patient": {"affiliate": 0.9, "referral": 0.5, "paid_ads": -0.5},
}
DRIFT_AFFILIATE_EFFECT = -1.0


def pick(rng, weights):
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def make_lead(rng, lead_id, month):
    drifted = month >= DRIFT_FROM
    lead_type = pick(rng, TYPE_MIX)
    mix = DRIFT_PATIENT_MIX if drifted and lead_type == "patient" else CHANNEL_MIX[lead_type]
    channel = pick(rng, mix)
    logit = BASE_LOG_ODDS[lead_type]
    row = {"lead_id": lead_id, "received_month": month, "lead_type": lead_type, "entry_channel": channel}

    if lead_type in ("therapist", "group_practice"):
        platforms = min(6, sum(rng.random() < 0.35 for _ in range(6)))
        major = int(platforms > 0 and rng.random() < 0.25 + 0.1 * platforms)
        direct = int(rng.random() < 0.6)
        logit += PLATFORM_EFFECT[lead_type] * platforms + DIRECT_CONTACT_EFFECT[lead_type] * direct
        if lead_type == "therapist":
            logit += MAJOR_PLATFORM_EFFECT * major
        row.update(platform_count=platforms, on_major_platform=major, has_direct_contact=direct, received_in_hours="")
    else:
        in_hours = int(rng.random() < 0.55)
        logit += IN_HOURS_EFFECT * in_hours
        row.update(platform_count="", on_major_platform="", has_direct_contact="", received_in_hours=in_hours)

    channel_effect = CHANNEL_EFFECT.get(lead_type, {}).get(channel, 0.0)
    if drifted and lead_type == "patient" and channel == "affiliate":
        channel_effect = DRIFT_AFFILIATE_EFFECT
    logit += channel_effect

    row["converted_90d"] = int(rng.random() < 1 / (1 + math.exp(-logit)))
    row["response_business_minutes"] = max(1, min(600, round(rng.lognormvariate(math.log(18), 0.8))))
    return row


def generate():
    rng = random.Random(SEED)
    rows = []
    for month in MONTHS:
        for _ in range(LEADS_PER_MONTH):
            rows.append(make_lead(rng, f"L{len(rows) + 1:05d}", month))
    return rows


def write(rows, path=OUT):
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    rows = generate()
    write(rows)
    print(f"wrote {len(rows)} leads to {OUT}")
