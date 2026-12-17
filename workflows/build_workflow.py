"""Write the sources into the n8n workflow file.

The workflow's Code node holds three things that are kept as separate files in this repo:
workflows/src/lead_logic.js, workflows/settings.example.json and the Slack templates in slack/.
The HubSpot read requests exactly the properties listed in hubspot/properties_schema.json
(`n8n_reads`). This script copies all of them into lead_routing_and_sla.n8n.json.

    python3 workflows/build_workflow.py           # rebuild
    python3 workflows/build_workflow.py --check   # exit 1 if the workflow is out of date
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / "workflows" / "lead_routing_and_sla.n8n.json"
LOGIC = ROOT / "workflows" / "src" / "lead_logic.js"
SETTINGS = ROOT / "workflows" / "settings.example.json"
SCHEMA = ROOT / "hubspot" / "properties_schema.json"
NEW_LEAD = ROOT / "slack" / "alert_new_lead.json"
SLA = ROOT / "slack" / "alert_sla_escalation.json"
CODE_NODE = "Decide next step"
READ_NODE = "Read lead from HubSpot"


def load_json(path):
    return json.loads(path.read_text())


def templates():
    sla = load_json(SLA)
    return {"new_lead": load_json(NEW_LEAD), "reminder": sla["reminder"], "escalation": sla["escalation"]}


def code_node_source():
    settings = json.dumps(load_json(SETTINGS), indent=2)
    slack = json.dumps(templates(), indent=2)
    return (
        "// Built by workflows/build_workflow.py. Edit workflows/src/lead_logic.js,\n"
        "// workflows/settings.example.json or slack/*.json, then rebuild.\n"
        "// SETTINGS holds owner IDs and Slack IDs: replace the placeholders before going live.\n"
        f"const SETTINGS = {settings};\n\n"
        f"const TEMPLATES = {slack};\n\n"
        f"{LOGIC.read_text().strip()}\n\n"
        "return { json: decide($input.item.json, new Date(), SETTINGS, TEMPLATES) };\n"
    )


def node(workflow, name):
    return next(n for n in workflow["nodes"] if n["name"] == name)


def build():
    workflow = load_json(WORKFLOW)
    node(workflow, CODE_NODE)["parameters"]["jsCode"] = code_node_source()
    query = node(workflow, READ_NODE)["parameters"]["queryParameters"]["parameters"]
    query[0] = {"name": "properties", "value": ",".join(load_json(SCHEMA)["n8n_reads"])}
    return json.dumps(workflow, indent=2, ensure_ascii=False) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the workflow file is out of date")
    args = parser.parse_args()
    built = build()
    if args.check:
        if WORKFLOW.read_text() != built:
            print(f"{WORKFLOW.relative_to(ROOT)} is out of date: run python3 workflows/build_workflow.py")
            return 1
        print(f"{WORKFLOW.relative_to(ROOT)} is up to date")
        return 0
    WORKFLOW.write_text(built)
    print(f"wrote {WORKFLOW.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
