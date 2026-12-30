const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('router_app.py', 'utf8');
const start = source.indexOf("const DAILY_UPTIME_KEY=");
const end = source.indexOf("        function updateUI(data)", start);
assert.ok(start >= 0 && end > start, 'Daily Uptime implementation must exist in router_app.py');
const implementation = source.slice(start, end) + '\n globalThis.__dailyHistory = dailyUptimeHistory;';

const storage = new Map();
const sandbox = {
  readLocalHistory: () => [],
  safeStorage: {
    getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value)
  },
  window: { __iraReportStartup: () => {} },
  historyFileLoaded: false,
  persistHistoryFile: () => {},
  setTimeout: () => 1,
  clearTimeout: () => {}
};
vm.runInNewContext(implementation, sandbox);

const beforeMidnight = Date.parse('2026-12-30T16:59:59.000Z'); // 23:59:59 WIB
sandbox.recordDailyUptimeSample(true, true, beforeMidnight);
sandbox.recordDailyUptimeSample(true, true, beforeMidnight + 2000);
let history = sandbox.__dailyHistory;
assert.equal(history.length, 2, 'interval must split at Asia/Jakarta midnight');
assert.equal(history.find(x => x.day === '2026-12-30').up_ms, 1000);
assert.equal(history.find(x => x.day === '2026-12-31').up_ms, 1000);

sandbox.recordDailyUptimeSample(false, false, beforeMidnight + 3000);
history = sandbox.__dailyHistory;
assert.equal(history.find(x => x.day === '2026-12-31').down_ms, 1000);

sandbox.recordDailyUptimeSample(true, true, beforeMidnight + 3000 + 180000);
history = sandbox.__dailyHistory;
assert.equal(history.find(x => x.day === '2026-12-31').up_ms, 1000,
  'gaps longer than two minutes must remain unclassified');

assert.ok(storage.has('ira_daily_uptime_history_v1'), 'daily uptime must persist to local cache');
console.log('Daily Uptime runtime tests passed.');
