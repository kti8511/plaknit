const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
assert.equal(html.replace(/\r\n/g, '\n'), fs.readFileSync(path.join(__dirname, 'public/index.html'), 'utf8').replace(/\r\n/g, '\n'));
for (const match of html.matchAll(/<script([^>]*)>([\s\S]*?)<\/script>/g)) {
  if (!match[1].includes('src=') && match[2].trim()) new vm.Script(match[2]);
}
const read = name => JSON.parse(html.match(new RegExp('^const ' + name + ' = (.+);$', 'm'))[1]);
const code = html.slice(html.indexOf('function buildDailyItemRows('), html.indexOf('function renderDailyItems('));
const dailyCode = html.slice(html.indexOf('function buildDailyMap('), html.indexOf('function buildHistoricalDailyMap('));
const context = vm.createContext({rawRows: read('rawRows'), MANUAL_SALES: read('MANUAL_SALES')});
vm.runInContext(code + dailyCode, context);
const sum = (rows, field) => rows.reduce((s, r) => s + r[field], 0);
const check = (retailer, start, end) => {
  const items = context.buildDailyItemRows(retailer, start, end, '2026');
  const summary = context.buildDailyMap(retailer).filter(d => (!start || d.date >= start) && (!end || d.date <= end));
  for (const key of ['qty', 'payment']) assert.equal(sum(items, key), sum(summary, key), [retailer, start, end, key].join(' '));
  return items;
};
for (const retailer of ['', ...new Set(context.rawRows.map(r => r.retailer))]) {
  check(retailer, '', '');
  check(retailer, '2026-10-16', '2026-10-18');
  check(retailer, '2026-10-16', '2026-10-16');
  check(retailer, '2026-10-17', '2026-10-17');
  check(retailer, '2026-10-18', '2026-10-18');
}
const weekend = check('', '2026-10-16', '2026-10-18');
assert.equal(sum(weekend, 'qty'), 36);
assert.equal(sum(weekend, 'payment'), 1023180);
assert.ok(weekend.some(r => ['XXL', '2XL'].includes(r.size) && r.qty < 0));
assert.ok(weekend.some(r => r.retailer === '무신사' && !r.size));
assert.ok(weekend.some(r => r.kind === 'adjustment' && r.qty === 0));
assert.equal(context.buildDailyItemRows('', '', '', '2025').length, 0);
assert.equal(context.buildDailyItemRows('', '2026-10-18', '2026-10-16', '2026').length, 0);
assert.equal(context.escapeDailyItemText('<img onerror="bad">&'), '&lt;img onerror=&quot;bad&quot;&gt;&amp;');

const daily = (date, qty, payment) => ({date, qty, payment, gross: payment, orders: 1});
const date = '2026-10-01';
context.rawRows = [
  {retailer: 'A', name: 'Pack', color: 'Black', size: 'XXL', daily: [daily(date, 2, 100), daily('2026-10-02', -1, -50)]},
  {retailer: 'B', name: 'Pack', color: 'Black', size: 'XXL', daily: [daily(date, 1, 70)]},
  {retailer: 'A', name: 'Shipping', source_type: '정산조정', daily: [daily(date, 0, 10)]},
];
context.MANUAL_SALES = [{date, retailers: [
  {retailer: 'A', qty: 2, payment: 110, items: [{name: 'Do not duplicate', qty: 2, payment: 110}]},
  {retailer: 'C', qty: 3, payment: 90, items: [{name: 'Unknown options', qty: 3, payment: 90}]},
  {retailer: 'D', qty: 1, payment: 40},
]}];
const synthetic = context.buildDailyItemRows('', '', '', '2026');
assert.equal(sum(synthetic, 'qty'), 6);
assert.equal(sum(synthetic, 'payment'), 260);
assert.equal(synthetic.filter(r => r.name === 'Pack').length, 2);
assert.ok(!synthetic.some(r => r.name === 'Do not duplicate'));
assert.ok(synthetic.some(r => r.retailer === 'C' && r.kind === 'unverified' && !r.size));
assert.ok(synthetic.some(r => r.retailer === 'D' && r.name === '상품 상세 미확인'));
context.MANUAL_SALES[0].retailers[0].qty = 3;
context.MANUAL_SALES[0].retailers[0].payment = 130;
const partial = context.buildDailyItemRows('A', date, date, '2026');
assert.equal(sum(partial, 'qty'), 3);
assert.equal(sum(partial, 'payment'), 130);
assert.ok(partial.some(r => r.kind === 'unverified' && r.qty === 1 && r.payment === 20));
// Set payment rows are split evenly per unit onto their components (same date, retailer, order).
context.MANUAL_SALES = [];
const comp = (name, size, so, d = date, qty = 1) => ({retailer: 'G', name, size, source_type: '세트분해', source_order: so, items_verified: true, daily: [daily(d, qty, 0)]});
const setPay = (name, so, payment, d = date) => ({retailer: 'G', name: name + ' 세트 결제액 (구성품 배분 제외)', source_type: '정산조정', source_order: so, daily: [daily(d, 0, payment)]});
context.rawRows = [
  setPay('Top SET', 'o1', 122201), comp('Top', 'XL', 'o1'), comp('Pants', 'XL', 'o1'),
  setPay('Top SET', 'o2', 122200), comp('Top', 'XL', 'o2'), comp('Pants', 'L', 'o2'),
  {retailer: 'G', name: 'Top', size: 'XL', source_type: '단품', items_verified: true, daily: [daily(date, 1, 76300)]},
  // ambiguous: no order number and two set types on the same day -> not allocated
  setPay('A SET', null, 1000, '2026-10-03'), setPay('B SET', null, 2000, '2026-10-03'), comp('A', 'M', null, '2026-10-03'), comp('B', 'M', null, '2026-10-03'),
];
const split = context.buildDailyItemRows('', '', '', '2026');
const find = (name, size) => split.find(r => r.name === name && r.size === size);
assert.equal(sum(split, 'payment'), 122201 + 122200 + 76300 + 3000);
assert.equal(find('Top', 'XL').qty, 3);
assert.equal(find('Top', 'XL').payment, 61101 + 61100 + 76300);
assert.equal(find('Pants', 'XL').payment, 61100);
assert.equal(find('Pants', 'L').payment, 61100);
assert.ok(!split.some(r => r.name === 'Top SET 세트 결제액 (구성품 배분 제외)'));
assert.equal(find('A', 'M').payment, 0);
assert.equal(split.filter(r => r.kind === 'adjustment').reduce((s, r) => s + r.payment, 0), 3000);
// Non-stock sales (group orders etc.) keep their money and are labelled separately.
context.rawRows = [{retailer: 'H', name: '단체주문', source_type: '단체주문', match_status: '비상품', non_stock: true, daily: [daily(date, 0, 5000)]}];
const nonStock = context.buildDailyItemRows('', '', '', '2026');
assert.equal(nonStock[0].kind, 'nonstock');
assert.equal(sum(nonStock, 'payment'), 5000);
console.log('PASS: generated HTML, daily/channel totals, refunds, adjustments, set split, unknown options, manual deduplication, date/year filters, escaping.');
