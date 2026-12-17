"""Routing rules, the business-hours SLA clock, duplicate events and the patient data boundary.

Times are in UTC. The example settings use America/New_York, which is UTC-5 in December and
UTC-4 after 2027-03-14.
"""

import json

import pytest

from conftest import SETTINGS, at, call, decide, lead, run_workflow_node

HOURS = SETTINGS["business_hours"]
MONDAY_9AM = "2026-12-07T14:00:00Z"


def new_therapist(**extra):
    props = dict(lead_type="therapist", lead_entry_channel="website", lead_received_at=MONDAY_9AM,
                 platform_count="3", on_major_platform="false", clay_enriched_at=MONDAY_9AM)
    props.update(extra)
    return lead(**props)


# ---- Routing -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("props", "queue"),
    [
        ({"lead_type": "therapist", "on_major_platform": "true", "platform_count": "1"}, "therapist_major_platform"),
        ({"lead_type": "therapist", "on_major_platform": "false", "platform_count": "2"}, "therapist_multi_platform"),
        ({"lead_type": "therapist", "on_major_platform": "false", "platform_count": "1"}, "therapist_few_platforms"),
        ({"lead_type": "therapist"}, "therapist_few_platforms"),
        ({"lead_type": "patient", "lead_entry_channel": "affiliate"}, "patient_partner"),
        ({"lead_type": "patient", "lead_entry_channel": "referral"}, "patient_partner"),
        ({"lead_type": "patient", "lead_entry_channel": "paid_ads"}, "patient_paid"),
        ({"lead_type": "patient", "lead_entry_channel": "website"}, "patient_direct"),
        ({"lead_type": "patient", "lead_entry_channel": "something new"}, "patient_direct"),
        ({"lead_type": "group_practice"}, "group_practice"),
        ({"lead_type": "unknown"}, "triage"),
        ({}, "triage"),
    ],
)
def test_route(props, queue):
    assert call("routeLead", props, SETTINGS) == queue


def test_group_practice_goes_to_the_dedicated_rep():
    out = decide(lead(lead_type="group_practice", lead_received_at=MONDAY_9AM, clay_enriched_at=MONDAY_9AM),
                 "2026-12-07T14:01:00Z")
    assert out["owner_id"] == SETTINGS["backstop_owner_id"] == "1004"


def test_owner_pick_is_stable_for_a_record():
    picks = {call("pickOwner", "therapist_multi_platform", "51234", SETTINGS) for _ in range(3)}
    assert len(picks) == 1


def test_existing_owner_keeps_the_lead():
    out = decide(new_therapist(hubspot_owner_id="1003"), "2026-12-07T14:01:00Z")
    assert out["action"] == "alert"
    assert out["owner_id"] == "1003"
    assert out["hubspot_patch"]["hubspot_owner_id"] == "1003"


# ---- Business hours ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "minutes"),
    [
        ("2026-12-07T14:00:00Z", "2026-12-07T14:30:00Z", 30),  # Monday 09:00-09:30
        ("2026-12-06T04:00:00Z", "2026-12-07T14:30:00Z", 30),  # Saturday 23:00 to Monday 09:30
        ("2026-12-04T21:45:00Z", "2026-12-07T14:15:00Z", 30),  # Friday 16:45 to Monday 09:15
        ("2026-12-07T23:00:00Z", "2026-12-08T13:59:00Z", 0),  # Monday 18:00 to Tuesday 08:59
        ("2027-03-12T21:00:00Z", "2027-03-15T14:00:00Z", 120),  # Friday 16:00 EST to Monday 10:00 EDT
        ("2026-12-24T21:45:00Z", "2026-12-28T14:15:00Z", 30),  # over the Christmas holiday and a weekend
        ("2026-12-07T15:00:00Z", "2026-12-07T14:00:00Z", 0),  # end before start
    ],
)
def test_business_minutes(start, end, minutes):
    assert call("businessMinutesBetween", at(start), at(end), HOURS) == minutes


@pytest.mark.parametrize(
    ("start", "due"),
    [
        ("2026-12-07T14:00:00Z", "2026-12-07T14:30:00.000Z"),  # Monday 09:00 -> 09:30
        ("2026-12-06T04:00:00Z", "2026-12-07T14:30:00.000Z"),  # Saturday 23:00 -> Monday 09:30
        ("2026-12-24T21:45:00Z", "2026-12-28T14:15:00.000Z"),  # Thursday 16:45 -> Monday 09:15
    ],
)
def test_reminder_due_time(start, due):
    assert call("addBusinessMinutes", at(start), 30, HOURS) == due


def test_saturday_night_lead_waits_for_monday_morning():
    received = "2026-12-06T04:00:00Z"  # Saturday 23:00
    first = decide(new_therapist(lead_received_at=received, clay_enriched_at=received), "2026-12-06T04:01:00Z")
    assert first["action"] == "alert"  # the alert itself goes out at once
    alerted = new_therapist(lead_received_at=received, clay_enriched_at=received, lead_sla_stage="alerted",
                            hubspot_owner_id="1001")
    assert decide(alerted, "2026-12-06T05:00:00Z")["action"] == "none"  # Sunday 00:00, wall clock 1 hour
    assert decide(alerted, "2026-12-07T14:29:00Z")["action"] == "none"  # Monday 09:29
    assert decide(alerted, "2026-12-07T14:30:00Z")["action"] == "remind"  # Monday 09:30
    reminded = new_therapist(lead_received_at=received, clay_enriched_at=received, lead_sla_stage="reminded",
                             hubspot_owner_id="1001")
    assert decide(reminded, "2026-12-07T14:59:00Z")["action"] == "none"
    assert decide(reminded, "2026-12-07T15:00:00Z")["action"] == "escalate"  # Monday 10:00


# ---- Escalation ----------------------------------------------------------------------------


def test_escalation_calls_the_backstop_and_keeps_the_owner():
    out = decide(new_therapist(lead_sla_stage="reminded", hubspot_owner_id="1001"), "2026-12-07T15:00:00Z")
    assert out["action"] == "escalate"
    assert "hubspot_owner_id" not in out["hubspot_patch"]
    assert out["hubspot_patch"]["lead_sla_stage"] == "escalated"
    assert "<@U00000004>" in out["slack"]["text"]  # the group-practice rep
    assert "<@U00000001> keeps the lead" in out["slack"]["text"]


def test_group_practice_lead_escalates_past_its_own_rep():
    out = decide(lead(lead_type="group_practice", lead_received_at=MONDAY_9AM, clay_enriched_at=MONDAY_9AM,
                      lead_sla_stage="reminded", hubspot_owner_id="1004"), "2026-12-07T15:00:00Z")
    assert out["action"] == "escalate"
    assert "<@U00000005>" in out["slack"]["text"]  # the fallback, since the owner is the backstop


def test_a_missed_sweep_escalates_without_a_late_reminder():
    out = decide(new_therapist(lead_sla_stage="alerted", hubspot_owner_id="1001"), "2026-12-07T15:15:00Z")
    assert out["action"] == "escalate"


# ---- Duplicate and out-of-order events -----------------------------------------------------


@pytest.mark.parametrize(
    ("stage", "now"),
    [
        ("alerted", "2026-12-07T14:10:00Z"),  # a repeat webhook 10 minutes after the alert
        ("reminded", "2026-12-07T14:45:00Z"),
        ("escalated", "2026-12-07T16:00:00Z"),
        ("contacted", "2026-12-07T16:00:00Z"),
    ],
)
def test_a_repeat_event_does_nothing(stage, now):
    assert decide(new_therapist(lead_sla_stage=stage, hubspot_owner_id="1001"), now)["action"] == "none"


def test_logged_outreach_stops_the_clock_and_records_response_time():
    out = decide(new_therapist(lead_sla_stage="reminded", hubspot_owner_id="1001",
                               notes_last_contacted="2026-12-07T14:42:00Z"), "2026-12-07T14:45:00Z")
    assert out["action"] == "record_outreach"
    assert out["slack"] is None
    assert out["hubspot_patch"] == {
        "lead_sla_stage": "contacted",
        "lead_first_outreach_at": "2026-12-07T14:42:00.000Z",
        "lead_response_business_minutes": 42,
    }


def test_outreach_from_before_the_lead_arrived_does_not_count():
    out = decide(new_therapist(lead_sla_stage="alerted", hubspot_owner_id="1001",
                               notes_last_contacted="2026-11-02T15:00:00Z"), "2026-12-07T14:10:00Z")
    assert out["action"] == "none"


def test_outreach_before_the_alert_skips_the_alert():
    out = decide(new_therapist(notes_last_contacted="2026-12-07T14:02:00Z"), "2026-12-07T14:05:00Z")
    assert out["action"] == "record_outreach"


# ---- Waiting for Clay ----------------------------------------------------------------------


def test_therapist_waits_for_clay_then_routes_without_it():
    waiting = new_therapist(clay_enriched_at=None, platform_count=None, on_major_platform=None)
    assert decide(waiting, "2026-12-07T14:05:00Z")["action"] == "wait"
    late = decide(waiting, "2026-12-07T14:10:00Z")
    assert late["action"] == "alert"
    assert late["queue"] == "therapist_few_platforms"
    assert "Not enriched yet" in json.dumps(late["slack"])


def test_patient_never_waits_for_clay():
    out = decide(lead(lead_type="patient", lead_entry_channel="paid_ads", lead_received_at=MONDAY_9AM),
                 "2026-12-07T14:00:30Z")
    assert out["action"] == "alert"
    assert out["queue"] == "patient_paid"


# ---- Patient data boundary -----------------------------------------------------------------

PII = {
    "firstname": "Jane",
    "lastname": "Roe",
    "email": "jane.roe@example.com",
    "phone": "(212) 555-0177",
    "message": "Looking for help with panic attacks",
}


@pytest.mark.parametrize("stage", [None, "alerted", "reminded"])
def test_no_patient_details_reach_slack_or_the_output(stage):
    record = lead(lead_type="patient", lead_entry_channel="Jane Roe, panic attacks", lead_received_at=MONDAY_9AM,
                  lead_sla_stage=stage, hubspot_owner_id="1003" if stage else None, **PII)
    now = "2026-12-07T15:00:00Z" if stage else "2026-12-07T14:01:00Z"
    out = decide(record, now)
    assert out["action"] in {"alert", "remind", "escalate"}
    dumped = json.dumps(out)
    for leaked in ["Jane", "Roe", "example.com", "555-0177", "panic"]:
        assert leaked not in dumped
    assert "Source*\\nOther" in dumped or "Source: Other" in dumped  # unknown channel shown as "Other"


def test_slack_messages_never_unfurl_links():
    for record, now in [
        (new_therapist(), "2026-12-07T14:01:00Z"),
        (new_therapist(lead_sla_stage="alerted", hubspot_owner_id="1001"), "2026-12-07T14:30:00Z"),
        (new_therapist(lead_sla_stage="reminded", hubspot_owner_id="1001"), "2026-12-07T15:00:00Z"),
    ]:
        message = decide(record, now)["slack"]
        assert message["unfurl_links"] is False and message["unfurl_media"] is False
        assert message["channel"] == SETTINGS["slack_channel_id"]
        assert "{{" not in json.dumps(message)


def test_unreadable_record_is_skipped():
    assert decide({"error": {"message": "404"}}, "2026-12-07T14:01:00Z")["action"] == "none"


# ---- The code that ships -------------------------------------------------------------------


def test_workflow_node_matches_the_source_logic():
    """Runs the Code node body from the n8n JSON, as n8n would, and compares it with lead_logic.js."""
    records = [
        new_therapist(),
        new_therapist(lead_sla_stage="alerted", hubspot_owner_id="1001"),
        lead(lead_type="patient", lead_entry_channel="affiliate", lead_received_at=MONDAY_9AM),
    ]
    now = "2026-12-07T14:31:00Z"
    assert run_workflow_node(records, now) == [decide(r, now) for r in records]
