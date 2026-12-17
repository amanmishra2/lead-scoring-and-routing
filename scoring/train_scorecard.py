"""Fit a transparent benchmark scorecard per lead type on the synthetic leads.

Production scored leads with HubSpot's predictive lead scoring, a model HubSpot doesn't expose.
This script is the open benchmark I'd run beside it: one logistic regression per lead type,
trained on 2026-01 to 2026-08 and tested on 2026-09 and 2026-10 (an out-of-time split), with
weights turned into scorecard points. The data is synthetic (make_synthetic_leads.py), so the
weights only recover effects planted there.

    python3 scoring/train_scorecard.py                  # print the results
    python3 scoring/train_scorecard.py --write-card     # refresh the table in model_card.md
    python3 scoring/train_scorecard.py --export-scores scored.csv   # all months, for monthly_check.py
"""

import argparse
import csv
import math
import re
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from monthly_check import top_decile_rate

HERE = Path(__file__).parent
DATA = HERE / "synthetic_leads.csv"
CARD = HERE / "model_card.md"
TRAIN_MONTHS = [f"2026-{m:02d}" for m in range(1, 9)]
TEST_MONTHS = ["2026-09", "2026-10"]
LEAD_TYPES = ["therapist", "patient", "group_practice"]
NUMERIC = {
    "therapist": ["platform_count", "on_major_platform", "has_direct_contact"],
    "patient": ["received_in_hours"],
    "group_practice": ["platform_count", "has_direct_contact"],
}
# One-hot channels; the first channel listed is the reference level (zero points).
CHANNELS = {
    "therapist": ["email", "word_of_mouth", "website", "organic", "paid_ads"],
    "patient": ["website", "affiliate", "organic", "email", "paid_ads", "referral"],
    "group_practice": [],
}
POINTS_TO_DOUBLE_ODDS = 20
CARD_START = "<!-- results:start -->"
CARD_END = "<!-- results:end -->"


def load(path=DATA):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def feature_names(lead_type):
    return NUMERIC[lead_type] + [f"channel={c}" for c in CHANNELS[lead_type][1:]]


def matrix(rows, lead_type):
    x = []
    for row in rows:
        values = [float(row[name]) for name in NUMERIC[lead_type]]
        values += [float(row["entry_channel"] == c) for c in CHANNELS[lead_type][1:]]
        x.append(values)
    return np.array(x), np.array([int(row["converted_90d"]) for row in rows])


def fit(rows, lead_type):
    train = [r for r in rows if r["lead_type"] == lead_type and r["received_month"] in TRAIN_MONTHS]
    x, y = matrix(train, lead_type)
    return LogisticRegression(C=1.0, max_iter=1000).fit(x, y)


def evaluate(rows):
    results = {}
    for lead_type in LEAD_TYPES:
        model = fit(rows, lead_type)
        test = [r for r in rows if r["lead_type"] == lead_type and r["received_month"] in TEST_MONTHS]
        x, y = matrix(test, lead_type)
        p = model.predict_proba(x)[:, 1]
        base = float(np.mean(y))
        top = top_decile_rate(p, y)
        n_train = sum(1 for r in rows if r["lead_type"] == lead_type and r["received_month"] in TRAIN_MONTHS)
        results[lead_type] = {
            "model": model,
            "n_train": n_train,
            "n_test": len(test),
            "base_rate": base,
            "auc": float(roc_auc_score(y, p)),
            "top_decile_rate": top,
            "lift": top / base if base else float("nan"),
        }
    return results


def points(coef):
    return round(coef * POINTS_TO_DOUBLE_ODDS / math.log(2))


def render_results(results):
    lines = [
        "Test months 2026-09 and 2026-10, trained on 2026-01 to 2026-08. Synthetic data.",
        "",
        "| Lead type | Train n | Test n | Test conversion | AUC | Top-decile conversion | Top-decile lift |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for lead_type, r in results.items():
        lines.append(
            f"| {lead_type} | {r['n_train']} | {r['n_test']} | {r['base_rate']:.1%} | {r['auc']:.2f} "
            f"| {r['top_decile_rate']:.1%} | {r['lift']:.1f}× |"
        )
    lines += ["", f"Scorecard points ({POINTS_TO_DOUBLE_ODDS} points double the odds of converting):", ""]
    lines += ["| Lead type | Feature | Weight (log-odds) | Points |", "|---|---|---:|---:|"]
    for lead_type, r in results.items():
        for name, coef in zip(feature_names(lead_type), r["model"].coef_[0]):
            lines.append(f"| {lead_type} | {name} | {coef:+.2f} | {points(coef):+d} |")
    return "\n".join(lines)


def write_card(text, card=CARD):
    body = card.read_text()
    pattern = re.compile(re.escape(CARD_START) + r".*?" + re.escape(CARD_END), re.S)
    if not pattern.search(body):
        raise SystemExit(f"{card} has no {CARD_START} ... {CARD_END} block")
    card.write_text(pattern.sub(lambda _: f"{CARD_START}\n{text}\n{CARD_END}", body))


def export_scores(rows, results, path):
    with open(path, "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["lead_id", "received_month", "lead_type", "entry_channel", "score", "converted_90d",
                         "response_business_minutes"])
        for lead_type in LEAD_TYPES:
            subset = [r for r in rows if r["lead_type"] == lead_type]
            x, _ = matrix(subset, lead_type)
            for row, p in zip(subset, results[lead_type]["model"].predict_proba(x)[:, 1]):
                writer.writerow([row["lead_id"], row["received_month"], lead_type, row["entry_channel"],
                                 f"{100 * p:.1f}", row["converted_90d"], row["response_business_minutes"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write-card", action="store_true", help="refresh the results block in model_card.md")
    parser.add_argument("--export-scores", type=Path, help="write every lead with its score to this CSV")
    args = parser.parse_args()
    rows = load()
    results = evaluate(rows)
    text = render_results(results)
    print(text)
    if args.write_card:
        write_card(text)
    if args.export_scores:
        export_scores(rows, results, args.export_scores)


if __name__ == "__main__":
    main()
