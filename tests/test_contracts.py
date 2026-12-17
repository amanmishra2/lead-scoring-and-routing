"""The files agree with each other: workflow, HubSpot properties, Clay contract, Slack templates."""

import json
import re
import subprocess
import sys

from conftest import ROOT, SCHEMA, SETTINGS, WORKFLOW, decide, lead, workflow_code

CUSTOM = {p["name"]: p for p in SCHEMA["inputs"]}
BUILTIN = {p["name"] for p in SCHEMA["builtin_properties_used"]}
NEVER_READ = {"firstname", "lastname", "email", "phone", "mobilephone", "address", "city", "zip",
              "date_of_birth", "message", "notes", "hs_content_membership_notes", "jobtitle"}


def nodes():
    return {n["name"]: n for n in WORKFLOW["nodes"]}


def test_workflow_file_is_built_from_the_sources():
    done = subprocess.run([sys.executable, str(ROOT / "workflows" / "build_workflow.py"), "--check"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_n8n_reads_no_identifying_or_free_text_property():
    reads = set(SCHEMA["n8n_reads"])
    assert not reads & NEVER_READ
    assert reads <= set(CUSTOM) | BUILTIN


def test_logic_reads_only_what_n8n_requests():
    source = (ROOT / "workflows" / "src" / "lead_logic.js").read_text()
    used = set(re.findall(r"props\.(\w+)", source))
    assert used <= set(SCHEMA["n8n_reads"]), used - set(SCHEMA["n8n_reads"])


def test_read_node_requests_exactly_the_allowed_properties():
    query = nodes()["Read lead from HubSpot"]["parameters"]["queryParameters"]["parameters"]
    assert query == [{"name": "properties", "value": ",".join(SCHEMA["n8n_reads"])}]


def test_every_property_the_workflow_writes_exists():
    received = "2026-12-07T14:00:00Z"
    base = dict(lead_type="therapist", lead_received_at=received, clay_enriched_at=received, platform_count="2")
    outputs = [
        decide(lead(**base), "2026-12-07T14:01:00Z"),
        decide(lead(**base, lead_sla_stage="alerted", hubspot_owner_id="1001"), "2026-12-07T14:30:00Z"),
        decide(lead(**base, lead_sla_stage="reminded", hubspot_owner_id="1001"), "2026-12-07T15:00:00Z"),
        decide(lead(**base, lead_sla_stage="escalated", notes_last_contacted="2026-12-07T15:05:00Z"),
               "2026-12-07T15:10:00Z"),
    ]
    assert [o["action"] for o in outputs] == ["alert", "remind", "escalate", "record_outreach"]
    for out in outputs:
        assert set(out["hubspot_patch"]) <= set(CUSTOM) | BUILTIN


def test_enum_values_written_are_valid_options():
    def options(name):
        return {o["value"] for o in CUSTOM[name]["options"]}

    assert set(SETTINGS["queues"]) == options("lead_queue")
    assert {"alerted", "reminded", "escalated", "contacted"} == options("lead_sla_stage")
    assert set(SETTINGS["patient_channel_queues"].values()) <= set(SETTINGS["queues"])


def test_property_definitions_are_valid_for_hubspot():
    for prop in SCHEMA["inputs"]:
        assert re.fullmatch(r"[a-z][a-z0-9_]*", prop["name"])
        assert prop["groupName"] == SCHEMA["group"]["name"]
        assert prop["type"] in {"enumeration", "datetime", "number", "bool", "string", "date"}
        if prop["type"] in {"enumeration", "bool"}:
            assert prop["options"]


def test_every_owner_in_a_queue_has_a_slack_user():
    owners = {o for q in SETTINGS["queues"].values() for o in q["owners"]}
    owners |= {SETTINGS["backstop_owner_id"], SETTINGS["backstop_fallback_owner_id"]}
    assert owners <= set(SETTINGS["owners"])
    assert SETTINGS["backstop_owner_id"] != SETTINGS["backstop_fallback_owner_id"]


def test_clay_never_takes_patient_leads():
    clay = json.loads((ROOT / "workflows" / "clay_enrichment_schema.json").read_text())
    assert clay["input_schema"]["properties"]["lead_type"]["enum"] == ["therapist", "group_practice"]
    assert "patient" not in clay["table"]["source"]["filter"]
    written = set(clay["write_back_schema"]["properties"]["properties"]["properties"])
    assert written <= set(CUSTOM) | BUILTIN


def test_workflow_wiring():
    by_name = nodes()
    for source, outputs in WORKFLOW["connections"].items():
        assert source in by_name
        for branch in outputs["main"]:
            for target in branch:
                assert target["node"] in by_name
    # Save comes before the failure branch, so good items are saved before the run is failed.
    accepted = WORKFLOW["connections"]["Slack accepted it?"]["main"]
    assert accepted[0][0]["node"] == "Save to HubSpot"
    assert accepted[1][0]["node"] == "Fail the run: Slack rejected it"
    assert by_name["Post to Slack"]["onError"] == "continueRegularOutput"
    assert by_name["Decide next step"]["parameters"]["mode"] == "runOnceForEachItem"


def test_workflow_holds_no_secrets_and_keeps_no_successful_run_data():
    text = json.dumps(WORKFLOW)
    assert not re.search(r"xox[abp]-|pat-(na|eu)\d-|Bearer [A-Za-z0-9]", text)
    for node in WORKFLOW["nodes"]:
        for credential in node.get("credentials", {}).values():
            assert credential["id"] == "REPLACE_ME"
    assert WORKFLOW["settings"]["saveDataSuccessExecution"] == "none"


def test_code_node_ends_with_the_decide_call():
    assert workflow_code().rstrip().endswith("return { json: decide($input.item.json, new Date(), SETTINGS, TEMPLATES) };")
