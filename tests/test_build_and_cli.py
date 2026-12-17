"""The build script and the command lines the README tells you to run."""

import csv
import json
import subprocess
import sys

import pytest
import train_scorecard
from conftest import ROOT

import build_workflow


def test_check_fails_on_a_stale_workflow_and_a_rebuild_fixes_it(tmp_path, monkeypatch, capsys):
    stale = json.loads(build_workflow.WORKFLOW.read_text())
    build_workflow.node(stale, build_workflow.CODE_NODE)["parameters"]["jsCode"] = "// edited by hand"
    copy = tmp_path / "workflows" / "lead_routing_and_sla.n8n.json"
    copy.parent.mkdir()
    copy.write_text(json.dumps(stale, indent=2))
    monkeypatch.setattr(build_workflow, "ROOT", tmp_path)
    monkeypatch.setattr(build_workflow, "WORKFLOW", copy)

    monkeypatch.setattr(sys, "argv", ["build_workflow.py", "--check"])
    assert build_workflow.main() == 1
    assert "out of date" in capsys.readouterr().out

    monkeypatch.setattr(sys, "argv", ["build_workflow.py"])
    assert build_workflow.main() == 0
    assert copy.read_text() == (ROOT / "workflows" / "lead_routing_and_sla.n8n.json").read_text()

    monkeypatch.setattr(sys, "argv", ["build_workflow.py", "--check"])
    assert build_workflow.main() == 0


def test_write_card_replaces_only_the_results_block(tmp_path):
    card = tmp_path / "card.md"
    card.write_text(f"intro\n{train_scorecard.CARD_START}\nold\n{train_scorecard.CARD_END}\noutro\n")
    train_scorecard.write_card("new table", card=card)
    assert card.read_text() == f"intro\n{train_scorecard.CARD_START}\nnew table\n{train_scorecard.CARD_END}\noutro\n"


def test_write_card_refuses_a_card_without_the_results_block(tmp_path):
    card = tmp_path / "card.md"
    card.write_text("no markers here\n")
    with pytest.raises(SystemExit, match="results:start"):
        train_scorecard.write_card("new table", card=card)
    assert card.read_text() == "no markers here\n"


def test_export_scores_command_writes_one_row_per_lead(tmp_path):
    out = tmp_path / "scored.csv"
    done = subprocess.run([sys.executable, str(ROOT / "scoring" / "train_scorecard.py"), "--export-scores", str(out)],
                          cwd=tmp_path, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    with out.open() as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(train_scorecard.load())
    assert {row["lead_type"] for row in rows} == set(train_scorecard.LEAD_TYPES)
    assert all(0.0 <= float(row["score"]) <= 100.0 for row in rows)
