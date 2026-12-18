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
  assert.strictEqual(r.counted, 5);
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

/* ---------- 第三輪 ---------- */
test('T3：盤點／庫存日期不能晚於今天＋3 天', () => {
  assert.match(Inv.validDate('2027-12-17', '2026-12-17'), /未來|晚於/);
  assert.match(Inv.validDate('2026-12-21', '2026-12-17'), /未來|晚於/);
  assert.strictEqual(Inv.validDate('2026-12-20', '2026-12-17'), '');
});
test('T3：早於今天 60 天以上要再問', () => {
  assert.strictEqual(Inv.oldDate('2025-12-20', '2026-12-17'), true);
  assert.strictEqual(Inv.oldDate('2026-10-18', '2026-12-17'), true);
  assert.strictEqual(Inv.oldDate('2026-10-19', '2026-12-17'), false);
  assert.strictEqual(Inv.oldDate('2026-12-17', '2026-12-17'), false);
});
test('T4：日期要晚於最後一次已鎖定的盤點', () => {
  const counts = [{id: 'a', status: 'locked', startDate: '2026-11-03'}, {id: 'b', status: 'locked', startDate: '2026-10-01'}, {id: 'c', status: 'counting', startDate: '2026-12-17'}];
  assert.match(Calc.afterLocked('2025-12-20', counts, 'c'), /2026-11-03/);
  assert.match(Calc.afterLocked('2026-11-03', counts, 'c'), /2026-11-03/);
  assert.strictEqual(Calc.afterLocked('2026-11-04', counts, 'c'), '');
  assert.strictEqual(Calc.afterLocked('2025-01-01', [], 'c'), '');
});
test('T6：所有格子都空才算沒人點過', () => {
  assert.strictEqual(Calc.countEmpty({vendors: {}}), true);
  assert.strictEqual(Calc.countEmpty({vendors: {x: {status: 'counting', counts: {a: {updatedAt: 1}}}}}), true, '點了又清空還是空的');
  assert.strictEqual(Calc.countEmpty({vendors: {x: {status: 'counting', counts: {a: {counted: 0}}}}}), false, '0 也是點過');
  assert.strictEqual(Calc.countEmpty({vendors: {x: {status: 'done', counts: {}}}}), false);
  assert.strictEqual(Calc.vendorEmpty({counts: {a: {}, b: {counted: null}}}), true);
  assert.strictEqual(Calc.vendorEmpty({counts: {a: {counted: 2}}}), false);
});
test('T1：月初做上個月月結，勾月底庫存且月份對就不警告', () => {
  const h = Inv.monthHint('2026-12-02', '2026-11', true);
  assert.strictEqual(h.warn, false);
  assert.match(h.msg, /月底庫存算進 11 月/);
  assert.doesNotMatch(h.msg, /不是上面選的/);
  assert.strictEqual(Inv.monthHint('2026-12-02', '2026-11', false).warn, true, '沒勾月底庫存就是算到別月');
  assert.strictEqual(Inv.monthHint('2026-11-28', '2026-12', false).warn, true);
  assert.strictEqual(Inv.monthHint('2026-12-16', '2026-12', false).msg, '');
});

/* ---------- 跨月週歸屬、應上傳日、提醒 ---------- */
// 期望值來自月曆：2026/12/25（五）、2027/1/1（五）、2027/4/30（五，勞動節補假）放假
const list = x => [...x].join(',');
test('週歸屬：週三在哪個月就算哪個月', () => {
  assert.strictEqual(list(Inv.fridaysOf('2026-11')), '2026-11-06,2026-11-13,2026-11-20,2026-11-27');
  assert.strictEqual(list(Inv.fridaysOf('2026-12')), '2026-12-04,2026-12-11,2026-12-18,2026-12-25,2027-01-01');
  assert.strictEqual(list(Inv.fridaysOf('2027-01')), '2027-01-08,2027-01-15,2027-01-22,2027-01-29');
  assert.strictEqual(Inv.monthOf('2027-01-01'), '2026-12');
});
test('週歸屬：三年內每一週剛好屬於一個月，不重複不漏', () => {
  const all = [];
  for(let y = 2026; y <= 2028; y++) for(let m = 1; m <= 12; m++) all.push(...Inv.fridaysOf(`${y}-${String(m).padStart(2, '0')}`));
  for(let i = 1; i < all.length; i++) assert.strictEqual(all[i], Inv.addDays(all[i - 1], 7));
});
test('12/31 上傳算進 12 月，月平均除以 5', () => {
  const docs = {'2026-12-04': wk(5000), '2026-12-11': wk(5000), '2026-12-18': wk(5000), '2026-12-25': wk(5000), '2027-01-01': wk(10000, '2026-12-31')};
  const r = Inv.month('2026-12', 'v', WD, docs, {}, {}, null, 300, '2026-12-31');
  assert.strictEqual(r.used, 5); assert.strictEqual(r.value, 12);
  assert.strictEqual(r.block.length, 0); assert.strictEqual(r.pending.length, 0);
  assert.strictEqual(Inv.monthHint('2026-12-31', '2026-12', true).msg, '');
});
test('應上傳日：平常週五，放假提前，跨月週用當月最後工作天', () => {
  assert.strictEqual(Inv.dueOf('2026-12-18'), '2026-12-18');
  assert.strictEqual(Inv.dueOf('2026-12-25'), '2026-12-24');
  assert.strictEqual(Inv.dueOf('2027-01-01'), '2026-12-31');
  assert.strictEqual(Inv.dueOf('2027-04-02'), '2027-03-31');
  assert.strictEqual(Inv.dueOf('2027-04-30'), '2027-04-29');
  assert.strictEqual(Inv.dueOf('2026-12-25', ['2026-12-24']), '2026-12-23', '公司另外放假');
  assert.strictEqual(Inv.meDue('2026-12'), '2026-12-31');
  assert.strictEqual(Inv.meDue('2026-11'), '2026-12-04', '月底是週一、二：跟著下一次的週庫存');
});
test('月底庫存自動勾選：當月最後工作天、1～5 號；已經有了就不再勾', () => {
  assert.strictEqual(Inv.autoTick('2026-12-31', {}), true);
  assert.strictEqual(Inv.autoTick('2026-12-18', {}), false);
  assert.strictEqual(Inv.autoTick('2026-12-04', {}), true);
  const has = {'2026-12': {invDate: '2026-12-31'}};
  assert.strictEqual(Inv.autoTick('2027-01-04', has), false, '不能蓋掉 12/31 那份');
  assert.strictEqual(Inv.autoTick('2026-12-31', has), true, '同一天重傳要一起更新');
});
test('上傳提醒：今天、明天、逾期、下一次', () => {
  const W = f => Object.fromEntries(f.map(x => [x, {}])), o = {hasWeek: true, hasME: true, meDocs: {}, skip: () => false, locked: () => false};
  const d3 = W(['2026-12-04', '2026-12-11', '2026-12-18']);
  const t = (today, weekDocs, x = {}) => Inv.uploadTasks(today, {...o, weekDocs, ...x}).map(a => `${a.due}:${a.level}:${a.me || ''}`).join('|');
  assert.strictEqual(t('2026-12-18', d3), '2026-12-24:next:');
  assert.strictEqual(t('2026-12-23', d3), '2026-12-24:tomorrow:');
  assert.strictEqual(t('2026-12-24', d3), '2026-12-24:today:');
  assert.strictEqual(t('2026-12-28', d3), '2026-12-24:late:|2026-12-31:next:2026-12');
  const d4 = W([...Object.keys(d3), '2026-12-25']);
  assert.strictEqual(t('2026-12-31', d4), '2026-12-31:today:2026-12');
  const d5 = W([...Object.keys(d4), '2027-01-01']);
  assert.strictEqual(t('2026-12-31', d5), '2026-12-31:today:2026-12', '週庫存傳了但沒勾月底庫存，還要提醒');
  assert.strictEqual(t('2027-01-02', d5, {meDocs: {'2026-12': {}}}), '2027-01-08:next:');
  assert.strictEqual(t('2026-12-28', d3, {skip: f => f === '2026-12-25'}), '2026-12-31:next:2026-12', '取消勾選的週不催');
  assert.strictEqual(t('2026-12-18', d3, {hasWeek: false}), '2026-12-31:next:2026-12', '只有月底庫存的廠商');
  assert.strictEqual(t('2026-12-18', d3, {hasWeek: false, hasME: false}), '');
});
test('另外放假的日子：格式不對要擋', () => {
  assert.strictEqual(list(Inv.parseDays('2026-12-24、2027/2/3').days), '2026-12-24,2027-02-03');
  assert.strictEqual(list(Inv.parseDays('2026-02-30 abc').bad), '2026-02-30,abc');
  assert.strictEqual(list(Inv.parseDays('').days), '');
});
