const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('router_app.py', 'utf8');
const start = source.indexOf('        function reconcileUsageCounters(input){');
const end = source.indexOf('        function saveDataUsageFile()', start);
assert.ok(start >= 0 && end > start, 'reconcileUsageCounters must be present');
const functionSource = source.slice(start, end);

function makeContext(date, persistedState) {
  const state = persistedState || {
    version: 4,
    counter_offsets: { day: { rx: 0, tx: 0 }, month: { rx: 0, tx: 0 }, total: { rx: 0, tx: 0 } },
    daily: { latest: null, last: null },
    monthly: { latest: null, last: null },
    total: { latest: null, last: null },
    rollover: { day: null, month: null },
    unallocated: [],
    recovery: { counter_reset: false, data_gap: false, missed_days: 0, missed_months: 0 },
    history: { speed: [], daily: [], monthly: [], total: [] },
  };
  const context = {
    dataUsageFileLoaded: true,
    pendingUsageSnapshot: null,
    dataUsageState: state,
    USAGE_HISTORY_LIMITS: { speed: 30, daily: 10080, monthly: 24, total: 10080 },
    usageDateKey: () => date.value,
    usageIsoWib: () => date.value + 'T12:00:00+07:00',
    usageDayDiff: (a, b) => Math.round((Date.parse(a + 'T00:00:00Z') - Date.parse(b + 'T00:00:00Z')) / 86400000),
    usageMonthDiff: (a, b) => { const [ay, am] = a.split('-').map(Number); const [by, bm] = b.split('-').map(Number); return (ay - by) * 12 + am - bm; },
    addUsageGap: (from, to, rx, tx, reason) => { state.unallocated.push({ from, to, download_bytes: rx, upload_bytes: tx, reason }); state.recovery.data_gap = true; },
    markUsagePeriodIncomplete: () => {},
    updateUsagePeriod: (period, key, rx, tx, now) => {
      const bucket = state[period === 'day' ? 'daily' : 'monthly'];
      if (bucket.latest && bucket.latest.date !== key) bucket.last = bucket.latest;
      bucket.latest = { date: key, timestamp: now, download_bytes: rx, upload_bytes: tx, total_bytes: rx + tx, source: 'router', status: 'actual' };
    },
    upsertUsageMonth: sample => {
      const list = state.history.monthly;
      const index = list.findIndex(item => (item.month || item.date) === sample.date);
      const item = { ...sample, month: sample.date };
      if (index >= 0) list[index] = item; else list.push(item);
    },
    appendUsageHistory: (kind, sample, interval) => {
      const list = state.history[kind];
      const last = list[list.length - 1];
      if (last && sample.timestamp - last.timestamp < interval) return;
      list.push(sample);
    },
    saveDataUsageFile: () => {},
    renderUsageHistoryCharts: () => {},
    Date,
    Math,
    Number,
    String,
    Array,
    Object,
  };
  vm.runInNewContext(functionSource, context);
  return context;
}

function snapshot(dayRx, dayTx, monthRx, monthTx, totalRx, totalTx) {
  return { dayRx, dayTx, monthRx, monthTx, totalRx, totalTx };
}

const date = { value: '2026-12-29' };
const first = makeContext(date);
first.reconcileUsageCounters(snapshot(100, 50, 500, 200, 1000, 500));
assert.equal(first.dataUsageState.total.latest.download_bytes, 1000);
assert.equal(first.dataUsageState.daily.latest.download_bytes, 100);

// All three router counters reset during the same calendar period. Offsets must
// preserve the accumulated totals and mark the unknowable reset interval once.
first.reconcileUsageCounters(snapshot(10, 5, 20, 10, 30, 15));
assert.equal(first.dataUsageState.daily.latest.download_bytes, 110);
assert.equal(first.dataUsageState.monthly.latest.download_bytes, 520);
assert.equal(first.dataUsageState.total.latest.download_bytes, 1030);
assert.equal(first.dataUsageState.recovery.counter_reset, true);
assert.equal(first.dataUsageState.unallocated.length, 1);

// Subsequent samples add only the new delta; identical repeated samples do not
// add another increment or another reset gap.
first.reconcileUsageCounters(snapshot(20, 8, 40, 15, 60, 25));
assert.equal(first.dataUsageState.daily.latest.download_bytes, 120);
assert.equal(first.dataUsageState.monthly.latest.download_bytes, 540);
assert.equal(first.dataUsageState.total.latest.download_bytes, 1060);
first.reconcileUsageCounters(snapshot(20, 8, 40, 15, 60, 25));
assert.equal(first.dataUsageState.total.latest.download_bytes, 1060);
assert.equal(first.dataUsageState.unallocated.length, 1);

// A restart must retain offsets from the persisted snapshot.
const restored = makeContext(date, JSON.parse(JSON.stringify(first.dataUsageState)));
restored.reconcileUsageCounters(snapshot(25, 10, 45, 18, 70, 30));
assert.equal(restored.dataUsageState.total.latest.download_bytes, 1070);
assert.equal(restored.dataUsageState.daily.latest.download_bytes, 125);

// Daily rollover clears only the daily offset; monthly and lifetime totals stay monotonic.
date.value = '2026-12-30';
restored.reconcileUsageCounters(snapshot(3, 2, 50, 20, 80, 35));
assert.equal(restored.dataUsageState.daily.latest.download_bytes, 3);
assert.equal(restored.dataUsageState.monthly.latest.download_bytes, 550);
assert.equal(restored.dataUsageState.total.latest.download_bytes, 1080);

// Missing counters are not silently converted to zero.
const before = JSON.stringify(restored.dataUsageState.last_snapshot);
restored.reconcileUsageCounters(snapshot(null, 0, 50, 20, 80, 35));
assert.equal(JSON.stringify(restored.dataUsageState.last_snapshot), before);

process.stdout.write('B2 data usage reconciliation tests passed.\\n');

const chartStart = source.indexOf('        const CHART_ANIMATION_CYCLE=20000;');
const chartEnd = source.indexOf('        let signalHistoryAnimationPaused', chartStart);
assert.ok(chartStart >= 0 && chartEnd > chartStart, 'chart animation controls must be present');
let clock = 1000;
const preferenceStore = new Map();
const chartContext = {
  safeStorage: {
    getItem: key => preferenceStore.has(key) ? preferenceStore.get(key) : null,
    setItem: (key, value) => preferenceStore.set(key, String(value)),
  },
  performance: { now: () => clock },
  window: {},
  Array,
  Number,
  String,
};
vm.runInNewContext(source.slice(chartStart, chartEnd), chartContext);
chartContext.setChartAnimationPhase('usage', false, []);
clock += 5000;
chartContext.setChartAnimationPhase('usage', true, []);
const pausedPhase = Number(preferenceStore.get('usage_history_paused_phase'));
assert.equal(pausedPhase, 5000);
clock += 10000;
assert.equal(chartContext.currentChartAnimPhase('usage', true), pausedPhase);
chartContext.setChartAnimationPhase('usage', false, []);
clock += 2000;
assert.equal(chartContext.currentChartAnimPhase('usage', false), pausedPhase + 2000);
preferenceStore.set('usage_history_paused_phase', 'not-a-number');
assert.equal(chartContext.currentChartAnimPhase('usage', true), 0);

process.stdout.write('B2 Pause/Play phase tests passed.\\n');


const dailyStart = source.indexOf("const DAILY_UPTIME_KEY=");
const dailyEnd = source.indexOf("        function updateUI(data)", dailyStart);
assert.ok(dailyStart >= 0 && dailyEnd > dailyStart, 'Daily Uptime implementation must exist');
const dailyStorage = new Map();
const dailyContext = {
  readLocalHistory: () => [],
  safeStorage: {
    getItem: key => dailyStorage.get(key) ?? null,
    setItem: (key, value) => dailyStorage.set(key, value),
  },
  window: { __iraReportStartup: () => {} },
  historyFileLoaded: false,
  persistHistoryFile: () => {},
  setTimeout: () => 1,
  clearTimeout: () => {},
};
vm.runInNewContext(source.slice(dailyStart, dailyEnd) +
  '\n globalThis.__dailyHistory = dailyUptimeHistory;', dailyContext);
const localMidnight = new Date(2026, 11, 31, 0, 0, 0, 0).getTime();
const beforeLocalMidnight = localMidnight - 1000;
dailyContext.recordDailyUptimeSample(true, true, beforeLocalMidnight);
dailyContext.recordDailyUptimeSample(true, true, beforeJakartaMidnight + 2000);
let dailyHistory = dailyContext.__dailyHistory;
assert.equal(dailyHistory.length, 2, 'uptime interval must split at device-local midnight');
assert.equal(dailyHistory.find(item => item.day === '2026-12-30').up_ms, 1000);
assert.equal(dailyHistory.find(item => item.day === '2026-12-31').up_ms, 1000);
dailyContext.recordDailyUptimeSample(false, false, beforeJakartaMidnight + 3000);
dailyHistory = dailyContext.__dailyHistory;
assert.equal(dailyHistory.find(item => item.day === '2026-12-31').down_ms, 1000);
dailyContext.recordDailyUptimeSample(true, true, beforeJakartaMidnight + 183000);
dailyHistory = dailyContext.__dailyHistory;
assert.equal(dailyHistory.find(item => item.day === '2026-12-31').up_ms, 1000,
  'telemetry gaps longer than two minutes must not be guessed');
assert.ok(dailyStorage.has('ira_daily_uptime_history_v1'));
process.stdout.write('Daily Uptime runtime tests passed.\\n');
