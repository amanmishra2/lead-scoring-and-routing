"""Check a lead score against outcomes once a month, and report response times.

Input is a CSV export with the columns lead_type, received_month, score and converted_90d, plus
response_business_minutes if you have it. It works the same on HubSpot's "Likelihood to close"
export as on the benchmark's scores (train_scorecard.py --export-scores). Check a month once
90 days have passed, so every lead in it has had time to convert.

For the month checked, each lead type gets: lead count, conversion rate, top-decile lift, PSI
(population stability index) of the score against the baseline months, and median and p90
response time in business minutes. Any tripped flag makes the script exit 1, so a scheduled run
can post the table to Slack.

    python3 scoring/monthly_check.py scored.csv --month 2026-12
"""

import argparse
import csv
import math
import sys

import numpy as np

MIN_LEADS_FOR_LIFT = 100


def load(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def top_decile_rate(scores, outcomes):
    """Conversion rate of the top 10% of leads by score.

    Scores often tie (a patient score built from a few channels has a handful of values). Leads
    tied at the cut-off count at their group's average rate, so the order of the rows in the
    file can't change the answer.
    """
    scores, outcomes = np.asarray(scores, float), np.asarray(outcomes, float)
    k = max(1, math.ceil(len(scores) * 0.1))
    cutoff = np.sort(scores)[::-1][k - 1]
    above = scores > cutoff
    tied = scores == cutoff
    return float((outcomes[above].sum() + (k - above.sum()) * outcomes[tied].mean()) / k)


def top_decile_lift(scores, outcomes):
    base = float(np.mean(outcomes))
    return top_decile_rate(scores, outcomes) / base if base else float("nan")


def psi(baseline, current, bins=10):
    """Population stability index of current against baseline, on the baseline's decile edges."""
    baseline, current = np.asarray(baseline, float), np.asarray(current, float)
    edges = np.unique(np.quantile(baseline, np.linspace(0, 1, bins + 1)[1:-1]))
    expected = np.bincount(np.searchsorted(edges, baseline, side="right"), minlength=len(edges) + 1) / len(baseline)
    actual = np.bincount(np.searchsorted(edges, current, side="right"), minlength=len(edges) + 1) / len(current)
    expected, actual = np.clip(expected, 1e-4, None), np.clip(actual, 1e-4, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def percentile(values, q):
    return float(np.percentile(np.asarray(values, float), q)) if len(values) else float("nan")


def check(rows, month, baseline_months, min_lift=1.2, max_psi=0.2, max_p90=60):
    report = []
    for lead_type in sorted({r["lead_type"] for r in rows}):
        current = [r for r in rows if r["lead_type"] == lead_type and r["received_month"] == month]
        base = [r for r in rows if r["lead_type"] == lead_type and r["received_month"] in baseline_months]
        if not current or not base:
            continue
        scores = [float(r["score"]) for r in current]
        outcomes = [int(r["converted_90d"]) for r in current]
        minutes = [float(r["response_business_minutes"]) for r in current if r.get("response_business_minutes")]
        row = {
            "lead_type": lead_type,
            "n": len(current),
            "conversion": float(np.mean(outcomes)),
            "lift": top_decile_lift(scores, outcomes),
            "psi": psi([float(r["score"]) for r in base], scores),
            "p50": percentile(minutes, 50),
            "p90": percentile(minutes, 90),
            "flags": [],
        }
        if len(current) < MIN_LEADS_FOR_LIFT:
            row["flags"].append(f"under {MIN_LEADS_FOR_LIFT} leads: lift not judged")
        elif row["lift"] < min_lift:
            row["flags"].append(f"top-decile lift under {min_lift}")
        if row["psi"] > max_psi:
            row["flags"].append(f"score shift (PSI over {max_psi})")
        if minutes and row["p90"] > max_p90:
            row["flags"].append(f"p90 response over {max_p90} business minutes")
        report.append(row)
    return report


def render(report, month):
    lines = [
        f"Score and response-time check for {month}",
        "",
        "| Lead type | Leads | Conversion | Top-decile lift | PSI | Response p50 | Response p90 | Flags |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for r in report:
        lines.append(
            f"| {r['lead_type']} | {r['n']} | {r['conversion']:.1%} | {r['lift']:.1f}× | {r['psi']:.2f} "
            f"| {r['p50']:.0f} min | {r['p90']:.0f} min | {'; '.join(r['flags']) or 'none'} |"
        )
    return "\n".join(lines)


def tripped(report):
    return any(not f.startswith("under ") for r in report for f in r["flags"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("csv")
    parser.add_argument("--month", help="YYYY-MM to check (default: the latest month in the file)")
    parser.add_argument("--min-lift", type=float, default=1.2)
    parser.add_argument("--max-psi", type=float, default=0.2)
    parser.add_argument("--max-p90", type=float, default=60, help="business minutes")
    args = parser.parse_args(argv)
    rows = load(args.csv)
    months = sorted({r["received_month"] for r in rows})
    month = args.month or months[-1]
    baseline = [m for m in months if m < month][-6:]
    report = check(rows, month, baseline, args.min_lift, args.max_psi, args.max_p90)
    print(render(report, month))
    print(f"\nBaseline for PSI: {baseline[0]} to {baseline[-1]}.")
    return 1 if tripped(report) else 0


if __name__ == "__main__":
    sys.exit(main())
