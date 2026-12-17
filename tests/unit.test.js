// 執行：node --test tests/unit.test.js
const test = require('node:test'), assert = require('node:assert');
const {Inv, Calc} = require('./load')();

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

// N1 設定檢查：空白、啟用的單位 0、名稱空白都要擋；單位有改要列出來
const baseSt = () => ({
  types: {pallet_goods: {name: '棧板（商品）', unit: 1, group: 'goods', enabled: true, order: 1}, rack_s: {name: '白色貨架 小', unit: 0.25, group: 'goods', enabled: false, order: 6}},
  groups: {goods: {name: '商品倉儲'}, pack: {name: '包材倉儲'}}, diffThreshold: 1, conflictMinutes: 10, invChangePct: 20,
});

test('N1：單位清空（null）要擋，並指出是哪一格', () => {
  const st = baseSt(); st.types.pallet_goods.unit = null;
  const r = Calc.checkSettings(st, baseSt());
  assert.strictEqual(r.errors.length, 1);
  assert.strictEqual(r.errors[0].path, 'types.pallet_goods.unit');
  assert.match(r.errors[0].msg, /棧板（商品）/);
});

test('N1：啟用的種類單位填 0 要擋；沒啟用的 0 可以', () => {
  const a = baseSt(); a.types.pallet_goods.unit = 0;
  assert.strictEqual(Calc.checkSettings(a, baseSt()).errors[0].path, 'types.pallet_goods.unit');
  const b = baseSt(); b.types.rack_s.unit = 0;
  assert.strictEqual(Calc.checkSettings(b, baseSt()).errors.length, 0);
});

test('N1：名稱、收費項目名稱、門檻清空都要擋', () => {
  const st = baseSt(); st.types.pallet_goods.name = '  '; st.groups.pack.name = ''; st.diffThreshold = null;
  const paths = Calc.checkSettings(st, baseSt()).errors.map(e => e.path).sort();
  assert.deepStrictEqual([...paths], ['diffThreshold', 'groups.pack.name', 'types.pallet_goods.name']);
});

test('N1：單位有改要列出「舊 → 新」', () => {
  const st = baseSt(); st.types.pallet_goods.unit = 0.5;
  const r = Calc.checkSettings(st, baseSt());
  assert.strictEqual(r.errors.length, 0);
  assert.deepStrictEqual([...r.changes], ['棧板（商品）單位 1 → 0.5']);
});

// N5 數字差很多：預設單格 > 50，或 ≥ 上次 5 倍（上次 > 0）
const W5 = {countWarnMax: 50, countWarnTimes: 5};
test('N5：bigJump 單格超過上限或是上次的好幾倍要提醒', () => {
  assert.match(Calc.bigJump(999, 0, W5), /上次是 0，這次 999/);
  assert.ok(Calc.bigJump(51, null, W5));
  assert.ok(Calc.bigJump(10, 2, W5));
  assert.strictEqual(Calc.bigJump(9, 2, W5), '');
  assert.strictEqual(Calc.bigJump(50, 0, W5), '');
  assert.strictEqual(Calc.bigJump(3, 0, W5), '', '上次 0 這次 3 不算暴增');
});
test('N5：bigChange 換算跟上次差超過 % 才算', () => {
  assert.strictEqual(Calc.bigChange(1002, 2.5, 50), 39980);
  assert.strictEqual(Calc.bigChange(0, 3.5, 50), -100);
  assert.strictEqual(Calc.bigChange(3, 2.5, 50), null);
  assert.strictEqual(Calc.bigChange(5, 0, 50), null, '上次 0 沒有比例可比');
  assert.strictEqual(Calc.bigChange(5, null, 50), null);
});
