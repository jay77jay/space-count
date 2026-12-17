// 執行：node --test tests/unit.test.js
const test = require('node:test'), assert = require('node:assert');
const {Inv} = require('./load')();

test('Bug 2：validDate 擋掉打字途中的怪年份與格式錯誤', () => {
  for(const d of ['0002-12-20', '0020-12-20', '2062-12-20', '2026/12/16', '']) assert.ok(Inv.validDate(d, '2026-12-16'), `應該要擋：${d}`);
  assert.match(Inv.validDate('0002-12-20', '2026-12-16'), /年份/);
  assert.strictEqual(Inv.validDate('2026-12-18', '2026-12-16'), '');
  assert.strictEqual(Inv.validDate('2026-11-28', '2026-12-16'), '');
  assert.strictEqual(Inv.validDate('2027-01-03', '2027-01-03'), '');
});

// Bug 3 的測試資料：每週庫存÷500，12 月有 12/4、12/11、12/18、12/25 四週
const WD = {method: 'weekDiv', divisor: 500, round: 'd1'};
const wk = (qty, invDate) => ({invDate, vendors: {v: {found: true, sgName: 'x', qty}}});
const twoWeeks = {'2026-12-04': wk(5910, '2026-12-04'), '2026-12-11': wk(5883, '2026-12-11')};
const has = (arr, s) => arr.some(x => x.includes(s));

test('Bug 3：還沒到的週放進 pending，不算錯誤', () => {
  const r = Inv.month('2026-12', 'v', WD, twoWeeks, {}, {}, null, 30, '2026-12-16');
  assert.ok(!has(r.block, '12/18') && !has(r.block, '12/25'), r.block.join('|'));
  assert.ok(has(r.pending, '12/18'), (r.pending || []).join('|'));
  assert.strictEqual(r.weeks.find(w => w.friday === '2026-12-18').future, true);
  assert.strictEqual(r.weeks.find(w => w.friday === '2026-12-18').missing, false);
  assert.strictEqual(r.value, 11.8);
  assert.strictEqual(r.used, 2);
  assert.strictEqual(r.counted, 4);
});

test('Bug 3：已經過了的週沒資料，仍然擋住', () => {
  const r = Inv.month('2026-12', 'v', WD, {'2026-12-04': twoWeeks['2026-12-04']}, {}, {}, null, 30, '2026-12-16');
  assert.ok(has(r.block, '12/11'), r.block.join('|'));
});

test('Bug 3：週五當天還沒上傳算「還沒到」', () => {
  const r = Inv.month('2026-12', 'v', WD, twoWeeks, {}, {}, null, 30, '2026-12-18');
  assert.ok(has(r.pending, '12/18') && !has(r.block, '12/18'));
});

test('Bug 3：月底庫存在月份結束前是 pending，過了上傳期才擋', () => {
  const ME = {method: 'monthEnd', divisor: 800, round: 'ceil'};
  const a = Inv.month('2026-12', 'v', ME, {}, {}, {}, null, 30, '2026-12-16');
  assert.strictEqual(a.block.length, 0, a.block.join('|'));
  assert.strictEqual(a.pending.length, 1);
  const b = Inv.month('2026-12', 'v', ME, {}, {}, {}, null, 30, '2027-01-06');
  assert.strictEqual(b.block.length, 1);
  assert.strictEqual(b.pending.length, 0);
});

test('Bug 3：沒傳 today 時行為和原本一樣', () => {
  const r = Inv.month('2026-12', 'v', WD, twoWeeks, {}, {}, null, 30);
  assert.ok(has(r.block, '12/18'));
  assert.strictEqual((r.pending || []).length, 0);
});
