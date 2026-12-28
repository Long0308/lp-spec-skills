'use strict';
// Kiểm tĩnh trên mã nguồn giao diện và lõi: những điều không thể thấy bằng cách chạy số liệu.
// Chạy: node --test web/core/
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const project = require('../data/da1.js');
const read = (rel) => fs.readFileSync(path.join(__dirname, '..', rel), 'utf8');
const appSrc = read('app/app.js');
const coreSrc = read('core/bao-gia-core.js');
const storeSrc = read('core/bao-gia-store.js');

test('hằng namespace SVG là MỘT chuỗi trơn viết thẳng, không ghép từ nhiều mảnh', () => {
  const lines = appSrc.split('\n').filter((l) => l.includes('var XMLNS_SVG ='));
  assert.equal(lines.length, 1);
  const m = /^\s*var XMLNS_SVG = '([^'+\[\]]+)';\s*$/.exec(lines[0]);
  assert.ok(m, 'phải là một chuỗi trơn, không có +, [ hay .join: ' + lines[0]);
  assert.ok(m[1].endsWith('//www.w3.org/2000/svg'), 'phải là định danh namespace SVG');
  assert.equal(/\[\s*'http/.test(appSrc), false, 'không được dựng địa chỉ từ mảng');
  // ngoài đúng chuỗi namespace SVG đó, không còn địa chỉ có giao thức http hoặc https nào trong giao diện, lõi, kho
  [['app.js', appSrc], ['bao-gia-core.js', coreSrc], ['bao-gia-store.js', storeSrc]].forEach(([name, src]) => {
    const urls = (src.match(/https?:\/\/[^\s'"`)]+/g) || []).filter((u) => u !== m[1]);
    assert.deepEqual(urls, [], name);
  });
});

// bỏ chú thích để chỉ xét mã chạy (chú thích tiếng Việt có thể trùng chữ với một nhãn như "Quy ước")
function withoutComments(src) {
  return src.replace(/\/\*[\s\S]*?\*\//g, '').replace(/(^|[^:'"])\/\/.*$/gm, '$1');
}

// các câu báo của ô Kiểm (nguyên văn Excel) được phép chứa chữ giống nhãn, ví dụ "Chờ chốt: thuế suất đang 0 %"
const Core = require('./bao-gia-core.js');
function withoutCheckTexts(src) {
  return Object.values(Core.TEXT).reduce((acc, text) => acc.split(text).join(''), src);
}

test('không gõ cứng nhãn trạng thái đơn giá: nhãn hiển thị luôn đọc từ dữ liệu dự án', () => {
  const labels = Array.from(new Set(Object.values(project.don_gia).map((d) => d.trang_thai)));
  assert.ok(labels.length >= 4, 'dữ liệu có nhiều nhãn khác nhau: ' + labels.join(' | '));
  labels.forEach((label) => {
    [['app.js', appSrc], ['bao-gia-core.js', coreSrc], ['bao-gia-store.js', storeSrc]].forEach(([name, src]) => {
      assert.equal(withoutCheckTexts(withoutComments(src)).includes(label), false, `${name} không được chứa nguyên văn nhãn "${label}" trong mã chạy`);
    });
  });
  // chữ trên ô lấy từ meta.trang_thai
  assert.ok(/text: meta\.trang_thai/.test(appSrc));
});

test('mọi nơi hiển thị thuế suất đi qua cùng một hàm rateText', () => {
  const all = appSrc.match(/vatRate/g) || [];
  const viaRateText = appSrc.match(/rateText\([^)]*vatRate/g) || [];
  assert.ok(all.length >= 3, 'ít nhất ba chỗ hiển thị thuế suất (ô nhập, thẻ số, chân bảng)');
  assert.equal(viaRateText.length, all.length, 'mọi chỗ dùng vatRate đều nằm trong rateText(...)');
  assert.equal(/vatRate\s*\*\s*100/.test(appSrc), false);
});

test('giao diện không tự đoán đơn vị VAT: không còn nhánh "lớn hơn 1 là phần trăm" ở bất kỳ tệp nào', () => {
  [['app.js', appSrc], ['bao-gia-core.js', coreSrc], ['bao-gia-store.js', storeSrc]].forEach(([name, src]) => {
    assert.equal(/n\s*>\s*1\s*\?\s*n\s*\/\s*100/.test(src), false, name);
  });
});

test('class và biến CSS của giao diện đều có tiền tố lpbg-', () => {
  const css = read('app/app.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const classes = new Set(css.match(/\.[a-z][\w-]*/gi) || []);
  const bad = Array.from(classes).filter((c) => !c.startsWith('.lpbg-'));
  assert.deepEqual(bad, [], 'class không có tiền tố: ' + bad.join(', '));
  assert.equal(/data-theme/.test(css + appSrc), false);
});
