"""The benchmark scorecard and the monthly score check, on the synthetic leads."""

import monthly_check
import numpy as np
import pytest
import train_scorecard
from conftest import ROOT

import make_synthetic_leads


@pytest.fixture(scope="module")
def results():
    return train_scorecard.evaluate(train_scorecard.load())


@pytest.fixture(scope="module")
def scored(tmp_path_factory, results):
    path = tmp_path_factory.mktemp("scores") / "scored.csv"
    train_scorecard.export_scores(train_scorecard.load(), results, path)
    return monthly_check.load(path)


def test_synthetic_data_is_reproducible(tmp_path):
    path = tmp_path / "leads.csv"
    make_synthetic_leads.write(make_synthetic_leads.generate(), path)
    assert path.read_text() == (ROOT / "scoring" / "synthetic_leads.csv").read_text()


def test_model_card_shows_the_current_results(results):
    card = (ROOT / "scoring" / "model_card.md").read_text()
    block = card.split(train_scorecard.CARD_START)[1].split(train_scorecard.CARD_END)[0].strip()
    assert block == train_scorecard.render_results(results)


@pytest.mark.parametrize("lead_type", ["therapist", "patient", "group_practice"])
def test_scorecard_ranks_better_than_chance(results, lead_type):
    assert results[lead_type]["auc"] > 0.6
    assert results[lead_type]["lift"] > 1.4


def test_monthly_check_passes_a_normal_month(scored):
    months = sorted({r["received_month"] for r in scored})
    report = monthly_check.check(scored, "2026-10", [m for m in months if m < "2026-10"][-6:])
    assert not monthly_check.tripped(report)


def test_monthly_check_catches_the_planted_affiliate_drift(scored):
    months = sorted({r["received_month"] for r in scored})
    report = monthly_check.check(scored, "2026-12", [m for m in months if m < "2026-12"][-6:])
    patient = next(r for r in report if r["lead_type"] == "patient")
    assert any("lift" in f for f in patient["flags"])
    assert any("PSI" in f for f in patient["flags"])
    therapist = next(r for r in report if r["lead_type"] == "therapist")
    assert therapist["flags"] == []


def test_monthly_check_exit_code(tmp_path, results):
    path = tmp_path / "scored.csv"
    train_scorecard.export_scores(train_scorecard.load(), results, path)
    assert monthly_check.main([str(path), "--month", "2026-10"]) == 0
    assert monthly_check.main([str(path), "--month", "2026-12"]) == 1


def test_small_groups_are_reported_but_not_judged(scored):
    months = sorted({r["received_month"] for r in scored})
    report = monthly_check.check(scored, "2026-10", months[:9])
    practice = next(r for r in report if r["lead_type"] == "group_practice")
    assert practice["n"] < monthly_check.MIN_LEADS_FOR_LIFT
    assert practice["flags"] == [f"under {monthly_check.MIN_LEADS_FOR_LIFT} leads: lift not judged"]


def test_top_decile_handles_ties():
    assert monthly_check.top_decile_rate([1.0] * 10, [1, 0, 0, 0, 0, 0, 0, 0, 0, 1]) == pytest.approx(0.2)
    assert monthly_check.top_decile_rate(list(range(10)), [0] * 9 + [1]) == 1.0


def test_psi_is_zero_for_the_same_distribution():
    scores = np.linspace(0, 100, 500)
    assert monthly_check.psi(scores, scores) == pytest.approx(0, abs=1e-9)
    assert monthly_check.psi(scores, scores + 30) > 0.2


def test_response_percentiles():
    assert monthly_check.percentile([10, 20, 30, 40, 50], 50) == 30
    assert monthly_check.percentile([1] * 9 + [100], 90) == pytest.approx(10.9)
