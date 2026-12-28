'use strict';
// Kiểm phần lộ trình của lõi (computeRoadmap, addWorkdays, ceilRobust): ca tính tay bằng lịch thật, số ngày từ nhân lực,
// lỗi đầu vào, mô hình đối chứng đi từng ngày, và không phụ thuộc múi giờ của máy.
// Bản Python của cùng logic: core/lp_baogia/roadmap_logic.py (tests/test_roadmap_logic.py có bộ ca tính tay y hệt).
// Chạy: node --test web/core/bao-gia-roadmap.test.js
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const Core = require('./bao-gia-core.js');
const AREA = Core.ROADMAP.KIND.AREA;
const PACKAGE = Core.ROADMAP.KIND.PACKAGE;

function run(startDate, steps, holidays, labor, vertical) {
  return Core.computeRoadmap({ startDate: startDate, holidays: holidays || [], steps: steps, labor: labor || {}, verticalDaysPerPackage: vertical });
}
function manual(days, predecessor) { return { manualDays: days, predecessor: predecessor }; }
function areaStep(quantity, disciplines, extra) { return Object.assign({ quantity: quantity, quantityKind: AREA, disciplines: disciplines }, extra || {}); }
function span(r) { return r.steps.map((s) => [s.start, s.end]); }
function codes(r) { return r.errors.map((e) => e.code); }

// ---------------------------------------------------------------- mô hình đối chứng viết thô, độc lập với lõi
// Chỉ dùng Date.UTC (không phụ thuộc múi giờ) và đi từng ngày; lõi tự tính số ngày lịch bằng số nguyên.
function utcDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / 86400000;
}
function isoOfUtcDay(n) { return new Date(n * 86400000).toISOString().slice(0, 10); }
function weekdayOfUtcDay(n) { return new Date(n * 86400000).getUTCDay(); } // 0 = chủ nhật … 6 = thứ bảy
function excelWorkday(startIso, count, holidays) {
  const hol = new Set(holidays.map(utcDay));
  let day = utcDay(startIso);
  let left = count;
  while (left > 0) {
    day += 1;
    const w = weekdayOfUtcDay(day);
    if (w !== 0 && w !== 6 && !hol.has(day)) { left -= 1; }
  }
  return isoOfUtcDay(day);
}

test('tiền đề lịch của các ca tính tay là thật (thứ trong tuần)', () => {
  const facts = {
    '2026-12-25': 5, '2026-12-26': 6, '2026-12-28': 1, '2026-12-30': 3, '2027-01-01': 5,
    '2028-02-25': 5, '2028-02-28': 1, '2028-02-29': 2, '2027-02-26': 5,
    '2027-02-03': 3, '2027-02-04': 4, '2027-02-08': 1, '2027-02-12': 5, '2027-02-15': 1,
    '2027-03-01': 1, '2027-03-04': 4, '2027-03-26': 5
  };
  Object.keys(facts).forEach((iso) => assert.equal(weekdayOfUtcDay(utcDay(iso)), facts[iso], iso)); // getUTCDay: 1 = thứ hai … 6 = thứ bảy, 0 = chủ nhật
});

// ---------------------------------------------------------------- d) ca tính tay bằng lịch thật
test('tính tay: bắt đầu thứ sáu, 3 ngày, kết thúc thứ ba', () => {
  // Thứ sáu 25/12/2026 là ngày 1; thứ hai 28 là ngày 2 (bỏ thứ bảy 26, chủ nhật 27); thứ ba 29 là ngày 3.
  const r = run('2026-12-25', [manual(3)]);
  assert.deepEqual([r.steps[0].start, r.steps[0].end, r.finishDate], ['2026-12-25', '2026-12-29', '2026-12-29']);
  assert.equal(weekdayOfUtcDay(utcDay('2026-12-29')), 2); // thứ ba
});

test('tính tay: ngày nghỉ giữa chừng đẩy ngày kết thúc', () => {
  // Thứ hai 28/12/2026, 5 ngày, nghỉ thứ tư 30/12: 28 (1), 29 (2), [30 nghỉ], 31 (3), 01/01/2027 (4), [T7, CN], 04/01 (5).
  assert.equal(run('2026-12-28', [manual(5)], ['2026-12-30']).steps[0].end, '2027-01-04');
  assert.equal(run('2026-12-28', [manual(5)]).steps[0].end, '2027-01-01');
});

test('tính tay: bắt đầu vào thứ bảy làm đúng công thức ô I và J của LO_TRINH', () => {
  // Ô I chỉ lấy ô ngày bắt đầu nên bước đầu bắt đầu đúng thứ bảy 26/12/2026; ô J = WORKDAY(thứ bảy, ngày − 1):
  // WORKDAY(T7, 0) = chính T7; WORKDAY(T7, 1) = T2 28; WORKDAY(T7, 2) = T3 29.
  assert.equal(run('2026-12-26', [manual(1)]).steps[0].end, '2026-12-26');
  assert.equal(run('2026-12-26', [manual(2)]).steps[0].end, '2026-12-28');
  assert.equal(run('2026-12-26', [manual(3)]).steps[0].end, '2026-12-29');
  assert.deepEqual(span(run('2026-12-26', [manual(1), manual(1, 1)])), [['2026-12-26', '2026-12-26'], ['2026-12-28', '2026-12-28']]);
});

test('tính tay: năm nhuận qua 29/02/2028', () => {
  // 2028 nhuận. Thứ sáu 25/02, 3 ngày: T6 25, T2 28, T3 29/02 (có thật).
  assert.equal(run('2028-02-25', [manual(3)]).steps[0].end, '2028-02-29');
  assert.equal(run('2028-02-25', [manual(4)]).steps[0].end, '2028-03-01');
  // năm thường 2027: T6 26/02, T2 01/03, T3 02/03
  assert.equal(run('2027-02-26', [manual(3)]).steps[0].end, '2027-03-02');
  assert.deepEqual(codes(run('2027-02-29', [manual(1)])), ['START_DATE_INVALID']);
  assert.deepEqual(codes(run('2028-02-29', [manual(1)])), []);
});

test('tính tay: qua Tết với 5 ngày nghỉ liền (có cả thứ bảy, chủ nhật)', () => {
  // Nghỉ T6 05/02 đến T3 09/02/2027. Bắt đầu T4 03/02, 4 ngày: 03 (1), 04 (2), [05 nghỉ, T7, CN, 08 nghỉ, 09 nghỉ], 10 (3), 11 (4).
  const tet = ['2027-02-05', '2027-02-06', '2027-02-07', '2027-02-08', '2027-02-09'];
  const r = run('2027-02-03', [manual(4), manual(1, 1)], tet);
  assert.equal(r.steps[0].end, '2027-02-11');
  assert.equal(r.steps[1].start, '2027-02-12');
});

test('tính tay: qua Tết với 5 ngày làm việc nghỉ liền', () => {
  // Nghỉ T2 08 đến T6 12/02/2027. Bắt đầu T5 04/02, 4 ngày: 04 (1), 05 (2), [T7, CN, cả tuần nghỉ], 15 (3), 16 (4).
  const week = ['2027-02-08', '2027-02-09', '2027-02-10', '2027-02-11', '2027-02-12'];
  assert.equal(run('2027-02-04', [manual(4)], week).steps[0].end, '2027-02-16');
  assert.equal(run('2027-02-04', [manual(4)]).steps[0].end, '2027-02-09');
});

test('tính tay: chuỗi 3 bước', () => {
  // T5 04/03/2027. Bước 1 (3 ngày): 04, 05, 08 → 08/03. Bước 2 (2 ngày): 09, 10 → 10/03. Bước 3 (4 ngày): 11, 12, 15, 16 → 16/03.
  const r = run('2027-03-04', [manual(3), manual(2, 1), manual(4, 2)]);
  assert.deepEqual(span(r), [['2027-03-04', '2027-03-08'], ['2027-03-09', '2027-03-10'], ['2027-03-11', '2027-03-16']]);
  assert.equal(r.finishDate, '2027-03-16');
  assert.equal(r.totalDays, 9);
  assert.equal(r.spanCalendarDays, 13); // 04/03 đến 16/03, gồm hai đầu
});

test('tính tay: nhánh song song, ngày hoàn thành là nhánh dài nhất', () => {
  // T2 01/03/2027. B1 (2 ngày): 01, 02. B2 (3 ngày, sau 1): 03, 04, 05. B3 (5 ngày, sau 1): 03, 04, 05, 08, 09. B4 (1 ngày, sau 2): T2 08.
  const r = run('2027-03-01', [manual(2), manual(3, 1), manual(5, 1), manual(1, 2)]);
  assert.deepEqual(span(r), [['2027-03-01', '2027-03-02'], ['2027-03-03', '2027-03-05'], ['2027-03-03', '2027-03-09'], ['2027-03-08', '2027-03-08']]);
  assert.equal(r.finishDate, '2027-03-09');
  assert.equal(r.totalDays, 11);
  assert.equal(r.spanCalendarDays, 9);
});

test('tính tay: bước đứng trước có số thứ tự lớn hơn (tham chiếu tiến) vẫn xếp được', () => {
  // Bước 2 bắt đầu T2 01/03, 3 ngày → 03/03; bước 1 sau bước 2: bắt đầu T5 04/03, 2 ngày: 04, 05.
  assert.deepEqual(span(run('2027-03-01', [manual(2, 2), manual(3)])), [['2027-03-04', '2027-03-05'], ['2027-03-01', '2027-03-03']]);
});

// ---------------------------------------------------------------- số ngày từ nhân lực
const LABOR = {
  arch: { productivity: 100, people: 3 },
  struct: { productivity: 80, people: 2 },
  vert: { productivity: null, people: 3 }
};

test('nhân lực: bước theo m²', () => {
  // 6000 / (100 × 3) = 20 ngày; từ T2 01/03/2027, 20 ngày làm việc = đúng 4 tuần, ngày 20 = T6 26/03.
  const s = run('2027-03-01', [areaStep(6000, ['arch'])], [], LABOR).steps[0];
  assert.deepEqual([s.daysFromLabor, s.daysEffective, s.daysSource, s.end], [20, 20, 'computed', '2027-03-26']);
});

test('nhân lực: các bộ môn song song, lấy số lớn nhất', () => {
  // arch 20 ngày; struct 6000 / (80 × 2) = 37,5 → 38. 38 ngày từ T2 01/03: 7 tuần đủ đến T6 16/04, rồi 19, 20, 21/04.
  const s = run('2027-03-01', [areaStep(6000, ['arch', 'struct'])], [], LABOR).steps[0];
  assert.deepEqual([s.daysFromLabor, s.end], [38, '2027-04-21']);
});

test('nhân lực: gói trục đứng', () => {
  // 12 gói × 2,5 ngày công / 3 người = 10; 4 người: 30 / 4 = 7,5 → 8
  const pkg = { quantity: 12, quantityKind: PACKAGE, disciplines: ['vert'] };
  assert.equal(run('2027-03-01', [pkg], [], LABOR, 2.5).steps[0].daysFromLabor, 10);
  assert.equal(run('2027-03-01', [pkg], [], { vert: { people: 4 } }, 2.5).steps[0].daysFromLabor, 8);
});

test('nhân lực: làm tròn lên bền với sai số dấu phẩy động', () => {
  assert.equal(6000 / (100 * 3), 20);
  assert.equal(Core.ceilRobust(6000 / (100 * 3)), 20);
  // 21 / 0,7 = 30,000000000000004 trong dấu phẩy động: Math.ceil thô ra 31, đúng phải là 30 (ROUNDUP(ROUND(x, 9), 0) của Excel)
  assert.ok(21 / (0.7 * 1) > 30 && Math.ceil(21 / (0.7 * 1)) === 31);
  assert.equal(Core.ceilRobust(21 / (0.7 * 1)), 30);
  assert.equal(run('2027-03-01', [areaStep(21, ['x'])], [], { x: { productivity: 0.7, people: 1 } }).steps[0].daysFromLabor, 30);
  assert.equal(run('2027-03-01', [areaStep(9, ['x'])], [], { x: { productivity: 0.3, people: 3 } }).steps[0].daysFromLabor, 10);
  // số lẻ thật vẫn lên: 6001 / 300 = 20,003 → 21
  assert.equal(run('2027-03-01', [areaStep(6001, ['arch'])], [], LABOR).steps[0].daysFromLabor, 21);
  assert.deepEqual([Core.ceilRobust(0), Core.ceilRobust(0.0000001), Core.ceilRobust(7.0000000000001), Core.ceilRobust(7.00001)], [0, 1, 7, 8]);
  // ranh giới đúng như ROUNDUP(ROUND(x, 9), 0): dư 4e-10 (làm tròn 9 chữ số về 20) còn 6e-10 (thành 20,000000001) thì lên 21
  assert.deepEqual([Core.ceilRobust(20.0000000004), Core.ceilRobust(20.0000000006)], [20, 21]);
  assert.equal(Core.ceilRobust(1e300), Math.ceil(1e300)); // không tràn khi x quá lớn
});

test('nhân lực: thiếu một số thì kết quả trống, không phải 0', () => {
  const steps = [
    areaStep(null, ['arch']),
    areaStep(500, ['arch', 'ghost']),
    areaStep(500, ['vert']),
    areaStep(500, []),
    { quantity: 3, quantityKind: PACKAGE, disciplines: ['arch'] }
  ];
  const r = run('2027-03-01', steps, [], LABOR);
  assert.deepEqual(r.steps.map((s) => s.daysFromLabor), [null, null, null, null, null]);
  assert.deepEqual(r.steps.map((s) => s.daysSource), ['missing', 'missing', 'missing', 'missing', 'missing']);
  assert.deepEqual(r.steps.map((s) => s.end), [null, null, null, null, null]);
  assert.equal(r.totalDays, null);
  assert.equal(r.finishDate, null);
  assert.deepEqual(r.errors, []);
});

test('nhập tay đè số tính; cả hai đều được báo', () => {
  const s = run('2027-03-01', [areaStep(6000, ['arch'], { manualDays: 5 })], [], LABOR).steps[0];
  assert.deepEqual([s.daysFromLabor, s.daysEffective, s.daysSource, s.end], [20, 5, 'manual', '2027-03-05']);
});

test('bước thiếu số ngày vẫn có ngày bắt đầu, bước sau nó không có ngày', () => {
  const r = run('2027-03-01', [manual(2), { predecessor: 1 }, manual(3, 2)]);
  assert.deepEqual(span(r), [['2027-03-01', '2027-03-02'], ['2027-03-03', null], [null, null]]);
  assert.equal(r.finishDate, '2027-03-02');
});

test('chưa nhập ngày bắt đầu thì mọi ngày trống, số ngày vẫn tính', () => {
  [undefined, null, '', '  '].forEach((blank) => {
    const r = run(blank, [manual(2)]);
    assert.deepEqual([r.steps[0].start, r.steps[0].end, r.finishDate, r.spanCalendarDays], [null, null, null, null]);
    assert.deepEqual([r.steps[0].daysEffective, r.totalDays, r.errors.length], [2, 2, 0]);
  });
});

// ---------------------------------------------------------------- lỗi đầu vào: trả danh sách, không ném, không tự sửa
test('số ngày nhập tay sai: báo lỗi, bước không có số ngày, không lùi về số tính', () => {
  [2.5, 0, -3, 'abc', true, Core.ROADMAP.MAX_DAYS + 1, NaN, Infinity, [], {}].forEach((bad) => {
    const r = run('2027-03-01', [areaStep(6000, ['arch'], { manualDays: bad }), manual(2, 1)], [], LABOR);
    assert.deepEqual(codes(r), ['MANUAL_DAYS_INVALID'], String(bad));
    assert.deepEqual([r.errors[0].field, r.errors[0].step], ['steps[0].manualDays', 1]);
    assert.deepEqual([r.steps[0].daysEffective, r.steps[0].daysSource, r.steps[0].end, r.steps[0].daysFromLabor], [null, 'missing', null, 20]);
    assert.equal(r.steps[1].start, null);
  });
  [3, 3.0, '3', ' 3 ', '3.0'].forEach((good) => assert.equal(run('2027-03-01', [manual(good)]).steps[0].daysEffective, 3));
});

test('bước đứng trước sai: không tồn tại, chính nó', () => {
  [[9, 'PREDECESSOR_MISSING'], [0, 'PREDECESSOR_MISSING'], [-1, 'PREDECESSOR_MISSING'], [1.5, 'PREDECESSOR_MISSING'],
    ['x', 'PREDECESSOR_MISSING'], [2, 'PREDECESSOR_SELF']].forEach(([pred, expect]) => {
    const r = run('2027-03-01', [manual(1), manual(2, pred), manual(1, 2)]);
    assert.deepEqual(codes(r), [expect], String(pred));
    assert.deepEqual([r.errors[0].field, r.errors[0].step], ['steps[1].predecessor', 2]);
    assert.equal(r.steps[0].end, '2027-03-01');
    assert.deepEqual([r.steps[1].start, r.steps[1].end, r.steps[2].start, r.steps[2].end], [null, null, null, null]);
  });
});

test('bước đứng trước tạo vòng: mỗi bước trong vòng một lỗi, bước treo vào vòng chỉ mất ngày', () => {
  const r = run('2027-03-01', [manual(1, 3), manual(1, 1), manual(1, 2), manual(1, 2), manual(2)]);
  assert.deepEqual(codes(r), ['PREDECESSOR_CYCLE', 'PREDECESSOR_CYCLE', 'PREDECESSOR_CYCLE']);
  assert.deepEqual(r.errors.map((e) => e.step), [1, 2, 3]);
  assert.deepEqual(span(r), [[null, null], [null, null], [null, null], [null, null], ['2027-03-01', '2027-03-02']]);
  assert.deepEqual(codes(run('2027-03-01', [manual(1, 2), manual(1, 1)])), ['PREDECESSOR_CYCLE', 'PREDECESSOR_CYCLE']);
  assert.deepEqual(codes(run('2027-03-01', [manual(1, 1)])), ['PREDECESSOR_SELF']);
});

test('nhân lực sai: năng suất ≤ 0, số người không nguyên hoặc ≤ 0', () => {
  const labor = {
    a: { productivity: 0, people: 3 },
    b: { productivity: -5, people: 3 },
    c: { productivity: 100, people: 2.5 },
    d: { productivity: 100, people: 0 },
    e: { productivity: 'abc', people: 'x' },
    ok: { productivity: 100, people: 3 }
  };
  const r = run('2027-03-01', [areaStep(600, ['a']), areaStep(600, ['ok'])], [], labor);
  assert.deepEqual(r.errors.map((e) => [e.code, e.field]), [
    ['PRODUCTIVITY_INVALID', 'labor.a.productivity'], ['PRODUCTIVITY_INVALID', 'labor.b.productivity'],
    ['PEOPLE_INVALID', 'labor.c.people'], ['PEOPLE_INVALID', 'labor.d.people'],
    ['PRODUCTIVITY_INVALID', 'labor.e.productivity'], ['PEOPLE_INVALID', 'labor.e.people']
  ]);
  assert.equal(r.steps[0].daysFromLabor, null);
  assert.equal(r.steps[1].daysFromLabor, 2);
});

test('ngày công trục đứng âm là lỗi; bằng 0 hợp lệ nhưng ra 0 ngày thì báo DAYS_ZERO', () => {
  const pkg = { quantity: 12, quantityKind: PACKAGE, disciplines: ['vert'] };
  [-1, -0.5, 'abc', NaN].forEach((bad) => {
    const r = run('2027-03-01', [pkg], [], LABOR, bad);
    assert.deepEqual([codes(r), r.steps[0].daysFromLabor], [['VERTICAL_DAYS_INVALID'], null]);
  });
  const zero = run('2027-03-01', [pkg], [], LABOR, 0);
  assert.deepEqual([zero.steps[0].daysFromLabor, codes(zero)], [0, ['DAYS_ZERO']]);
});

test('số ngày tính ra 0 hoặc quá lớn được báo, không xếp lịch; nhập tay thì không còn gì phải báo', () => {
  const r = run('2027-03-01', [areaStep(0, ['arch']), areaStep(0, ['arch'], { manualDays: 2 })], [], LABOR);
  assert.deepEqual(codes(r), ['DAYS_ZERO']);
  assert.equal(r.errors[0].step, 1);
  assert.deepEqual([r.steps[0].daysFromLabor, r.steps[0].daysEffective, r.steps[0].end], [0, null, null]);
  assert.deepEqual([r.steps[1].daysEffective, r.steps[1].end], [2, '2027-03-02']);
  const big = run('2027-03-01', [areaStep(1e12, ['arch'])], [], { arch: { productivity: 1, people: 1 } });
  assert.deepEqual([codes(big), big.steps[0].daysFromLabor, big.steps[0].end], [['DAYS_TOO_LARGE'], null, null]);
  assert.deepEqual(codes(run('2027-03-01', [areaStep(1e300, ['arch'])], [], { arch: { productivity: 1e-300, people: 1 } })), ['DAYS_TOO_LARGE']);
});

test('khối lượng và loại khối lượng sai', () => {
  const steps = [areaStep(-5, ['arch']), areaStep('abc', ['arch']), { quantity: 10, quantityKind: 'sqm', disciplines: ['arch'] },
    { quantity: 10, disciplines: ['arch'] }, { quantity: null, quantityKind: 'sqm' }];
  const r = run('2027-03-01', steps, [], LABOR);
  assert.deepEqual(codes(r), ['QUANTITY_INVALID', 'QUANTITY_INVALID', 'QUANTITY_KIND_INVALID', 'QUANTITY_KIND_INVALID']);
  assert.deepEqual(r.errors.map((e) => e.step), [1, 2, 3, 4]);
});

test('ngày sai báo lỗi và bị bỏ; ngày nghỉ hợp lệ vẫn có tác dụng', () => {
  const r = run('27/02/2027', [manual(1)], ['2027-02-30', 'x', '2027-03-02', '']);
  assert.deepEqual(r.errors.map((e) => [e.code, e.field]), [['START_DATE_INVALID', 'startDate'], ['HOLIDAY_INVALID', 'holidays[0]'], ['HOLIDAY_INVALID', 'holidays[1]']]);
  assert.equal(r.steps[0].start, null);
  const ok = run('2027-03-01', [manual(3)], ['2027-02-30', '2027-03-02']);
  assert.equal(ok.steps[0].end, '2027-03-04'); // 01, [02 nghỉ], 03, 04
  assert.deepEqual(codes(ok), ['HOLIDAY_INVALID']);
  assert.deepEqual(codes(run('1899-12-31', [manual(1)])), ['START_DATE_INVALID']);
  assert.deepEqual(codes(run(20270301, [manual(1)])), ['START_DATE_INVALID']);
});

test('ngày nghỉ: trùng ngày bắt đầu, trùng cuối tuần, trùng nhau', () => {
  // Ngày bắt đầu trùng ngày nghỉ không bị dời và vẫn là ngày 1 (WORKDAY không nhìn ngày bắt đầu): ngày 2 = T3 02/03.
  const a = run('2027-03-01', [manual(2)], ['2027-03-01']).steps[0];
  assert.deepEqual([a.start, a.end], ['2027-03-01', '2027-03-02']);
  const sat = ['2027-03-06', '2027-03-07'];
  assert.equal(run('2027-03-04', [manual(3)], sat).steps[0].end, '2027-03-08');
  assert.equal(run('2027-03-04', [manual(3)]).steps[0].end, '2027-03-08');
  assert.equal(run('2027-03-01', [manual(3)], ['2027-03-02', '2027-03-02', ' 2027-03-02 ']).steps[0].end, '2027-03-04');
});

test('ngày vượt năm 9999 là lỗi, không phải sập', () => {
  const r = run('9999-12-29', [manual(1), manual(5, 1)]);
  assert.deepEqual(codes(r), ['DATE_OUT_OF_RANGE']);
  assert.equal(r.errors[0].step, 2);
  assert.deepEqual([r.steps[0].end, r.steps[1].end], ['9999-12-29', null]);
});

test('đầu vào sai KIỂU thì ném lỗi nêu tên tham số (khác với ô nhập sai)', () => {
  assert.throws(() => Core.computeRoadmap(null), /input/);
  assert.throws(() => Core.computeRoadmap({ steps: 'x' }), /steps/);
  assert.throws(() => Core.computeRoadmap({ steps: [null] }), /steps\[0\]/);
  assert.throws(() => Core.computeRoadmap({ steps: [{ disciplines: 'arch' }] }), /disciplines/);
  assert.throws(() => Core.computeRoadmap({ labor: [] }), /labor/);
  assert.throws(() => Core.addWorkdays('2026-12-25', -1), /count/);
  assert.deepEqual(Core.computeRoadmap({}), { steps: [], finishDate: null, totalDays: null, spanCalendarDays: null, errors: [] });
});

test('rác không làm lõi sập', () => {
  let seed = 7;
  const next = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  const pool = [null, undefined, '', ' ', 'abc', 0, 1, -1, 2.5, 1e30, NaN, Infinity, true, '2027-03-01', '3', [], {}];
  const pick = (a) => a[Math.floor(next() * a.length)];
  for (let n = 0; n < 400; n++) {
    const steps = [];
    for (let i = 0, c = Math.floor(next() * 7); i < c; i++) {
      steps.push({ quantity: pick(pool), quantityKind: pick([undefined, 'area', 'package', 'x']), disciplines: [pick(['arch', 'vert', 'zz']), pick(['arch', 'zz'])],
        manualDays: pick(pool), predecessor: pick(pool.concat([2, 3, 4])) });
    }
    const r = Core.computeRoadmap({ startDate: pick(pool), holidays: [pick(pool), pick(pool)], steps: steps,
      labor: { arch: { productivity: pick(pool), people: pick(pool) }, vert: { productivity: pick(pool), people: pick(pool) } }, verticalDaysPerPackage: pick(pool) });
    assert.equal(r.steps.length, steps.length);
  }
});

// ---------------------------------------------------------------- WORKDAY so với mô hình đi từng ngày
test('addWorkdays trùng mô hình đi từng ngày trên 2000 ca có hạt giống', () => {
  let seed = 20261222;
  const next = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  const rnd = (lo, hi) => lo + Math.floor(next() * (hi - lo + 1));
  const base = utcDay('2026-01-01');
  for (let n = 0; n < 2000; n++) {
    const start = base + rnd(0, 1500);
    const count = rnd(0, 120);
    const holidays = [];
    for (let i = 0, c = rnd(0, 25); i < c; i++) { holidays.push(isoOfUtcDay(start + rnd(-5, 200))); }
    assert.equal(Core.addWorkdays(isoOfUtcDay(start), count, holidays), excelWorkday(isoOfUtcDay(start), count, holidays), isoOfUtcDay(start) + ' +' + count);
  }
});

test('addWorkdays: ca biên', () => {
  assert.equal(Core.addWorkdays('2026-12-25', 0), '2026-12-25');
  assert.equal(Core.addWorkdays('2026-12-26', 0), '2026-12-26');
  assert.equal(Core.addWorkdays('2026-12-26', 1), '2026-12-28');
  assert.equal(Core.addWorkdays('2026-12-27', 1), '2026-12-28');
  assert.equal(Core.addWorkdays('2026-12-25', 1), '2026-12-28');
  assert.equal(Core.addWorkdays('not a date', 1), null);
});

test('lộ trình trùng công thức ô I và J của LO_TRINH trên 400 đầu vào hợp lệ có hạt giống', () => {
  let seed = 39;
  const next = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
  const rnd = (lo, hi) => lo + Math.floor(next() * (hi - lo + 1));
  const labor = { a: { productivity: 100, people: 3 }, b: { productivity: 80, people: 2 }, v: { productivity: null, people: 3 } };
  const base = utcDay('2026-01-01');
  for (let t = 0; t < 400; t++) {
    const start = base + rnd(0, 1000);
    const holidays = [];
    for (let i = 0, c = rnd(0, 12); i < c; i++) { holidays.push(isoOfUtcDay(start + rnd(0, 150))); }
    const n = rnd(1, 10);
    const order = [];
    for (let i = 0; i < n; i++) { order.push(i); }
    for (let i = n - 1; i > 0; i--) { const j = rnd(0, i); const tmp = order[i]; order[i] = order[j]; order[j] = tmp; }
    const preds = [];
    for (let i = 0; i < n; i++) { preds.push(null); }
    order.forEach((k, pos) => { if (pos && next() < 0.7) { preds[k] = order[rnd(0, pos - 1)]; } });
    const steps = [];
    const days = [];
    for (let k = 0; k < n; k++) {
      const predecessor = preds[k] === null ? null : preds[k] + 1;
      const roll = next();
      if (roll < 0.45) {
        const d = rnd(1, 30);
        steps.push({ manualDays: d, predecessor: predecessor });
        days.push(d);
      } else if (roll < 0.8) {
        const pick = [[6000, ['a']], [4300, ['a', 'b']], [990, ['b']]][rnd(0, 2)];
        steps.push({ quantity: pick[0], quantityKind: AREA, disciplines: pick[1], predecessor: predecessor });
        days.push(Math.max.apply(null, pick[1].map((d) => Math.ceil(pick[0] / (labor[d].productivity * labor[d].people)))));
      } else {
        steps.push({ predecessor: predecessor });
        days.push(null);
      }
    }
    const startIso = isoOfUtcDay(start);
    const got = run(startIso, steps, holidays, labor);
    assert.deepEqual(got.errors, []);
    const memo = [];
    const solve = (k) => {
      if (memo[k]) { return memo[k]; }
      let first = startIso;
      if (preds[k] !== null) {
        const prevEnd = solve(preds[k])[1];
        first = prevEnd === null ? null : excelWorkday(prevEnd, 1, holidays);
      }
      const last = (first === null || days[k] === null) ? null : excelWorkday(first, days[k] - 1, holidays);
      memo[k] = [first, last];
      return memo[k];
    };
    for (let k = 0; k < n; k++) { assert.deepEqual([got.steps[k].start, got.steps[k].end], solve(k), 'ca ' + t + ' bước ' + (k + 1)); }
  }
});

// ---------------------------------------------------------------- không phụ thuộc múi giờ
test('kết quả không đổi khi múi giờ của máy đổi (UTC, Hồ Chí Minh, PST8PDT, EST5EDT)', () => {
  const input = { startDate: '2028-02-25', holidays: ['2028-02-29', '2028-03-02'], steps: [areaStep(6000, ['arch']), manual(7, 1), manual(3)], labor: LABOR };
  const original = process.env.TZ;
  try {
    const answers = ['UTC', 'Asia/Ho_Chi_Minh', 'PST8PDT', 'EST5EDT'].map((zone) => {
      process.env.TZ = zone;
      return JSON.stringify([Core.computeRoadmap(input), Core.addWorkdays('2028-02-25', 30, input.holidays)]);
    });
    answers.forEach((a) => assert.equal(a, answers[0]));
  } finally {
    if (original === undefined) { delete process.env.TZ; } else { process.env.TZ = original; }
  }
});

test('phần lộ trình của lõi không dùng đối tượng ngày của trình duyệt', () => {
  const src = fs.readFileSync(path.join(__dirname, 'bao-gia-core.js'), 'utf8');
  const code = src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"])\/\/.*$/gm, '$1');
  assert.equal(/\bnew Date\b|\bDate\.|getTimezoneOffset|toLocale|Intl\./.test(code), false);
});
