"""Shared helpers: run the JavaScript routing logic through Node from Python tests."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "workflows"))
sys.path.insert(0, str(ROOT / "scoring"))

import build_workflow  # noqa: E402

RUNNER = ROOT / "tests" / "run_logic.mjs"
SOURCE = (ROOT / "workflows" / "src" / "lead_logic.js").read_text()
SETTINGS = json.loads((ROOT / "workflows" / "settings.example.json").read_text())
TEMPLATES = build_workflow.templates()
WORKFLOW = json.loads((ROOT / "workflows" / "lead_routing_and_sla.n8n.json").read_text())
SCHEMA = json.loads((ROOT / "hubspot" / "properties_schema.json").read_text())

if shutil.which("node") is None:
    pytest.exit("These tests need Node.js 18 or later on PATH: the routing logic is JavaScript.", returncode=2)


def run_node(request):
    done = subprocess.run(
        ["node", str(RUNNER)], input=json.dumps(request), capture_output=True, text=True, timeout=60
    )
    if done.returncode != 0:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)


def call(name, *args):
    """Call one function from workflows/src/lead_logic.js. Pass datetimes as {"$date": iso}."""
    return run_node({"mode": "functions", "source": SOURCE, "calls": [[name, list(args)]]})[0]


def at(iso):
    return {"$date": iso}


def decide(record, now, settings=None):
    return call("decide", record, at(now), settings or SETTINGS, TEMPLATES)


def workflow_code():
    return next(n for n in WORKFLOW["nodes"] if n["name"] == "Decide next step")["parameters"]["jsCode"]


def run_workflow_node(records, now):
    return run_node({"mode": "workflow_node", "source": workflow_code(), "now": now, "records": records})


def lead(record_id="51234", **props):
    """A HubSpot contact as the API returns it: every property value is a string."""
    return {"id": record_id, "properties": {k: (None if v is None else str(v)) for k, v in props.items()}}
