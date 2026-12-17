// 從 index.html 抽出純函式區塊（Calc、Inv）在 vm 裡執行，不用開瀏覽器
const fs = require('fs'), path = require('path'), vm = require('vm');
module.exports = function load(){
  const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
  const a = html.indexOf('/* ================= 計算（純函式'), b = html.indexOf("if(typeof module !== 'undefined')");
  if(a < 0 || b < 0) throw new Error('找不到純函式區塊的標記');
  const helpers = "const r3 = x => Math.round(x * 1000) / 1000;\nconst isNum = x => x !== null && x !== undefined && x !== '' && !isNaN(+x);\nconst fmtN = x => (x === null || x === undefined || x === '') ? '' : String(r3(+x));\n";
  const ctx = {};
  vm.createContext(ctx);
  vm.runInContext(helpers + html.slice(a, b) + '\nthis.Calc = Calc; this.Inv = Inv; this.INV_METHODS = INV_METHODS;', ctx);
  return ctx;
};
