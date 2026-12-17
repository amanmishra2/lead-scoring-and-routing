/*
 * Routing and SLA logic for the n8n Code node "Decide next step".
 *
 * build_workflow.py pastes this file into lead_routing_and_sla.n8n.json, after the SETTINGS and
 * TEMPLATES constants and before the line that calls decide(). Edit it here, then rebuild.
 *
 * decide() is a pure function of (HubSpot record, now, settings, Slack templates). It makes no
 * network calls and reads no clock. Each webhook event and each 5-minute sweep re-reads the
 * record from HubSpot and asks the same question: what is the next step for this lead right now?
 * A duplicate or out-of-order event gets the same answer as the first one, so it does nothing.
 *
 * The SLA stage lives on the HubSpot record and only moves forward:
 *   new -> alerted -> reminded -> escalated, and any stage -> contacted.
 */

// Lower case: the labels sit mid-sentence in the Slack messages.
const LEAD_TYPE_LABELS = { therapist: 'therapist', patient: 'patient', group_practice: 'group practice' };
const CHANNEL_LABELS = {
  affiliate: 'Affiliate channel',
  organic: 'Organic',
  email: 'Email',
  paid_ads: 'Paid ads',
  website: 'Website',
  referral: 'Referral',
  word_of_mouth: 'Word of mouth',
  outbound_email: 'Outbound email',
};
// Option values of HubSpot's "Contact priority" property (hs_predictivescoringtier).
const PRIORITY_LABELS = { tier_1: 'Very high', tier_2: 'High', tier_3: 'Medium', tier_4: 'Low' };
// Clay enriches these lead types only. Patient leads never go to Clay.
const ENRICHED_TYPES = ['therapist', 'group_practice'];
const MINUTE_MS = 60 * 1000;
const DAY_MS = 24 * 60 * MINUTE_MS;

function parseTime(value) {
  if (value === null || value === undefined || value === '') return null;
  const text = String(value);
  const date = /^\d+$/.test(text) ? new Date(Number(text)) : new Date(text);
  return Number.isNaN(date.getTime()) ? null : date;
}

function toInt(value) {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  return Number.isFinite(number) ? Math.trunc(number) : null;
}

function isTrue(value) {
  return value === true || value === 'true';
}

// ---------------------------------------------------------------------------------------------
// Business hours. Time zones come from Intl, so daylight-saving changes are handled without a
// date library. Opening hours never start inside a DST gap, which keeps zonedTimeToUtc simple.

function zonedParts(date, timeZone) {
  const parts = new Intl.DateTimeFormat('en-US', {
    timeZone,
    hourCycle: 'h23',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).formatToParts(date);
  const get = (type) => Number(parts.find((part) => part.type === type).value);
  return { year: get('year'), month: get('month'), day: get('day'), hour: get('hour'), minute: get('minute'), second: get('second') };
}

function offsetMs(utcMs, timeZone) {
  const p = zonedParts(new Date(utcMs), timeZone);
  const wallAsUtc = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
  return wallAsUtc - Math.floor(utcMs / 1000) * 1000;
}

// The UTC instant (ms) at which the clock in timeZone shows year-month-day hour:minute.
function zonedTimeToUtc(year, month, day, hour, minute, timeZone) {
  const wallAsUtc = Date.UTC(year, month - 1, day, hour, minute);
  const first = wallAsUtc - offsetMs(wallAsUtc, timeZone);
  return wallAsUtc - offsetMs(first, timeZone);
}

function parseClock(hhmm) {
  const [hour, minute] = hhmm.split(':').map(Number);
  return { hour, minute };
}

// Calls visit(openMs, closeMs) for each working day, starting with the calendar day of `start`
// in the business time zone, until visit returns true or 1000 days have passed.
function eachWorkingDay(start, hours, visit) {
  const open = parseClock(hours.open);
  const close = parseClock(hours.close);
  const holidays = new Set(hours.holidays || []);
  const first = zonedParts(start, hours.timezone);
  let day = new Date(Date.UTC(first.year, first.month - 1, first.day));
  for (let i = 0; i < 1000; i += 1) {
    const isoDate = day.toISOString().slice(0, 10);
    if (hours.days.includes(day.getUTCDay()) && !holidays.has(isoDate)) {
      const y = day.getUTCFullYear();
      const m = day.getUTCMonth() + 1;
      const d = day.getUTCDate();
      const openMs = zonedTimeToUtc(y, m, d, open.hour, open.minute, hours.timezone);
      const closeMs = zonedTimeToUtc(y, m, d, close.hour, close.minute, hours.timezone);
      if (visit(openMs, closeMs)) return;
    }
    day = new Date(day.getTime() + DAY_MS);
  }
}

// Whole minutes between start and end that fall inside opening hours on working days.
function businessMinutesBetween(start, end, hours) {
  const startMs = start.getTime();
  const endMs = end.getTime();
  if (endMs <= startMs) return 0;
  let total = 0;
  eachWorkingDay(start, hours, (openMs, closeMs) => {
    if (openMs >= endMs) return true;
    total += Math.max(0, Math.min(closeMs, endMs) - Math.max(openMs, startMs));
    return false;
  });
  return Math.floor(total / MINUTE_MS);
}

// The instant at which `minutes` business minutes will have passed since start.
function addBusinessMinutes(start, minutes, hours) {
  let remaining = minutes * MINUTE_MS;
  let due = null;
  eachWorkingDay(start, hours, (openMs, closeMs) => {
    const from = Math.max(openMs, start.getTime());
    if (from >= closeMs) return false;
    if (remaining <= closeMs - from) {
      due = new Date(from + remaining);
      return true;
    }
    remaining -= closeMs - from;
    return false;
  });
  return due;
}

function formatLocal(date, hours) {
  return new Intl.DateTimeFormat('en-US', {
    timeZone: hours.timezone,
    weekday: 'short',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
    timeZoneName: 'short',
  }).format(date);
}

// ---------------------------------------------------------------------------------------------
// Routing. The inputs are the ones production used: platform count and the four largest national
// platforms for therapists, funnel entry for patients, one rep for group practices. The queue
// names and the 2-platform threshold belong to this reference version.

function routeLead(props, settings) {
  const type = props.lead_type;
  if (type === 'therapist') {
    if (isTrue(props.on_major_platform)) return 'therapist_major_platform';
    const count = toInt(props.platform_count);
    if (count !== null && count >= settings.therapist_multi_platform_min) return 'therapist_multi_platform';
    return 'therapist_few_platforms';
  }
  if (type === 'patient') {
    return settings.patient_channel_queues[props.lead_entry_channel] || settings.patient_channel_queues.default;
  }
  if (type === 'group_practice') return 'group_practice';
  return 'triage';
}

// Same record, same rep: a re-run or a duplicate event can't move the lead to someone else.
function pickOwner(queue, recordId, settings) {
  const owners = settings.queues[queue].owners;
  let hash = 0;
  for (const ch of String(recordId)) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return owners[hash % owners.length];
}

function backstopFor(ownerId, settings) {
  return ownerId === settings.backstop_owner_id ? settings.backstop_fallback_owner_id : settings.backstop_owner_id;
}

// ---------------------------------------------------------------------------------------------
// Slack messages. Every value comes from a fixed label table or is computed here; no HubSpot
// free text is copied into Slack. Unknown enum values become "Other", never the raw value.

function mention(ownerId, settings) {
  const owner = ownerId ? settings.owners[ownerId] : null;
  return owner && owner.slack_user_id ? `<@${owner.slack_user_id}>` : 'no mapped owner';
}

function escapeMrkdwn(text) {
  return String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function fill(node, values) {
  if (typeof node === 'string') {
    return node.replace(/\{\{(\w+)\}\}/g, (match, key) => {
      if (!(key in values)) throw new Error(`Slack template uses an unknown placeholder: ${key}`);
      return key.endsWith('_mention') ? values[key] : escapeMrkdwn(values[key]);
    });
  }
  if (Array.isArray(node)) return node.map((item) => fill(item, values));
  if (node && typeof node === 'object') {
    const out = {};
    for (const [key, value] of Object.entries(node)) out[key] = fill(value, values);
    return out;
  }
  return node;
}

function messageValues(recordId, props, received, now, settings, extra) {
  const hours = settings.business_hours;
  const likelihood = toInt(props.hs_predictivecontactscore_v2);
  const values = {
    record_id: recordId,
    record_url: `https://app.hubspot.com/contacts/${settings.hubspot_portal_id}/record/0-1/${recordId}`,
    lead_type: LEAD_TYPE_LABELS[props.lead_type] || 'unclassified',
    channel: CHANNEL_LABELS[props.lead_entry_channel] || 'Other',
    priority: PRIORITY_LABELS[props.hs_predictivescoringtier] || 'Not scored yet',
    likelihood: likelihood === null ? 'no score yet' : `${likelihood}% likely to close`,
    received: formatLocal(received, hours),
    reminder_due: formatLocal(addBusinessMinutes(received, settings.sla_minutes.reminder, hours), hours),
    waited: String(businessMinutesBetween(received, now, hours)),
    reminder_minutes: String(settings.sla_minutes.reminder),
    owner_mention: mention(props.hubspot_owner_id, settings),
    backstop_mention: 'no mapped owner',
  };
  if (ENRICHED_TYPES.includes(props.lead_type)) {
    values.detail_label = 'Platforms';
    if (!props.clay_enriched_at) {
      values.detail = 'Not enriched yet';
    } else {
      const count = toInt(props.platform_count) || 0;
      values.detail = `${count} listed${isTrue(props.on_major_platform) ? ', incl. one of the four largest' : ''}`;
    }
  } else {
    values.detail_label = 'Received';
    values.detail = values.received;
  }
  return Object.assign(values, extra);
}

function slackMessage(template, values, settings) {
  return Object.assign(
    { channel: settings.slack_channel_id, unfurl_links: false, unfurl_media: false },
    fill(template, values),
  );
}

// ---------------------------------------------------------------------------------------------

function result(recordId, action, reason, fields) {
  return Object.assign(
    { record_id: recordId, action, reason, queue: null, owner_id: null, slack: null, hubspot_patch: null },
    fields || {},
  );
}

function decide(record, now, settings, templates) {
  const recordId = record && record.id ? String(record.id) : null;
  if (!recordId || !record.properties) return result(recordId, 'none', 'record could not be read');
  const props = record.properties;
  const hours = settings.business_hours;
  const stage = props.lead_sla_stage || 'new';
  const received = parseTime(props.lead_received_at) || parseTime(props.createdate);
  if (!received) return result(recordId, 'none', 'no received time');
  if (stage === 'contacted') return result(recordId, 'none', 'first outreach already recorded');

  // First outreach: HubSpot sets "Last contacted" when a rep logs a call, a 1:1 email or a meeting.
  // Activity from before this lead arrived (an older record that came back) doesn't count.
  const contacted = parseTime(props.notes_last_contacted);
  if (contacted && contacted.getTime() >= received.getTime()) {
    return result(recordId, 'record_outreach', 'outreach logged in HubSpot', {
      owner_id: props.hubspot_owner_id || null,
      hubspot_patch: {
        lead_sla_stage: 'contacted',
        lead_first_outreach_at: contacted.toISOString(),
        lead_response_business_minutes: businessMinutesBetween(received, contacted, hours),
      },
    });
  }

  if (stage === 'new') {
    const waitingForClay = ENRICHED_TYPES.includes(props.lead_type) && !props.clay_enriched_at;
    if (waitingForClay && now.getTime() - received.getTime() < settings.enrichment_wait_minutes * MINUTE_MS) {
      return result(recordId, 'wait', 'waiting for Clay enrichment');
    }
    const queue = routeLead(props, settings);
    // The lead stays with its rep: an existing owner is never replaced.
    const ownerId = props.hubspot_owner_id || pickOwner(queue, recordId, settings);
    const values = messageValues(recordId, Object.assign({}, props, { hubspot_owner_id: ownerId }), received, now, settings, {
      queue_label: settings.queues[queue].label,
    });
    return result(recordId, 'alert', 'new lead', {
      queue,
      owner_id: ownerId,
      slack: slackMessage(templates.new_lead, values, settings),
      hubspot_patch: {
        hubspot_owner_id: ownerId,
        lead_queue: queue,
        lead_sla_stage: 'alerted',
        lead_alerted_at: now.toISOString(),
      },
    });
  }

  const waited = businessMinutesBetween(received, now, hours);
  const ownerId = props.hubspot_owner_id || null;

  if ((stage === 'alerted' || stage === 'reminded') && waited >= settings.sla_minutes.escalation) {
    const backstopId = backstopFor(ownerId, settings);
    const values = messageValues(recordId, props, received, now, settings, {
      backstop_mention: mention(backstopId, settings),
    });
    return result(recordId, 'escalate', `no outreach after ${waited} business minutes`, {
      owner_id: ownerId,
      slack: slackMessage(templates.escalation, values, settings),
      // No hubspot_owner_id here: the backstop helps, and the lead stays with its rep.
      hubspot_patch: { lead_sla_stage: 'escalated', lead_escalated_at: now.toISOString() },
    });
  }

  if (stage === 'alerted' && waited >= settings.sla_minutes.reminder) {
    const values = messageValues(recordId, props, received, now, settings, {});
    return result(recordId, 'remind', `no outreach after ${waited} business minutes`, {
      owner_id: ownerId,
      slack: slackMessage(templates.reminder, values, settings),
      hubspot_patch: { lead_sla_stage: 'reminded', lead_reminded_at: now.toISOString() },
    });
  }

  return result(recordId, 'none', `nothing due (stage ${stage}, ${waited} business minutes)`);
}
