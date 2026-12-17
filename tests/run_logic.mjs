// Test runner for the routing logic. Reads one JSON request on stdin and prints the results.
//
//   {"mode": "functions", "source": <lead_logic.js>, "calls": [["decide", [args...]], ...]}
//     calls the named functions; an argument {"$date": "<ISO time>"} becomes a Date.
//   {"mode": "workflow_node", "source": <the Code node's jsCode>, "now": "<ISO time>", "records": [...]}
//     runs the n8n Code node body as n8n would (one $input item per record), with the clock fixed at `now`.
import fs from 'node:fs';

const request = JSON.parse(fs.readFileSync(0, 'utf8'));

function revive(value) {
  if (value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length === 1 && '$date' in value) {
    return new Date(value.$date);
  }
  return value;
}

let output;
if (request.mode === 'functions') {
  const api = new Function(
    `${request.source}\nreturn { decide, businessMinutesBetween, addBusinessMinutes, routeLead, pickOwner };`,
  )();
  output = request.calls.map(([name, args]) => api[name](...args.map(revive)));
} else if (request.mode === 'workflow_node') {
  const fixed = Date.parse(request.now);
  class FixedDate extends Date {
    constructor(...args) {
      if (args.length) super(...args);
      else super(fixed);
    }
    static now() {
      return fixed;
    }
  }
  const body = new Function('$input', 'Date', request.source);
  output = request.records.map((record) => body({ item: { json: record } }, FixedDate).json);
} else {
  throw new Error(`unknown mode ${request.mode}`);
}
process.stdout.write(JSON.stringify(output));
