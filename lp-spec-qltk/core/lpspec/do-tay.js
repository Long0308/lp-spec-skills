/* ĐO TAY trên bản vẽ: dài, diện tích, đếm, trừ. Dùng chung cho trang ống (tuyen.html) và trang điện (dien-to.html).
   HandMeasure({svg, at, host, key, name, scale, view}) — key() là khoá lưu (có job và dấu tệp PDF, để nét đo không lẫn sang bản vẽ khác), name() là tên tờ in ra CSV, at(x, y) đổi toạ độ màn hình ra pt trên tờ, scale() trả mét trên 1 pt, view() trả bề rộng đang nhìn (pt).
   Mỗi hạng mục (condition) có tên, kiểu đo, màu và nét gạch riêng; tổng chạy theo khi vẽ. Lưu trong trình duyệt theo tờ và bộ. */
function HandMeasure(o) {
  const NS = "http://www.w3.org/2000/svg", COLORS = ["#0B4FD9", "#D00000", "#3E8914", "#8A2BE2", "#0E7C86", "#C2187A", "#134611", "#7A0F2B"];
  const HATCH = {"45": "M0 8L8 0", "135": "M0 0L8 8", "ngang": "M0 4H8", "dọc": "M4 0V8", "ô": "M0 4H8M4 0V8"}, UNIT = {dai: "m", dien_tich: "m²", dem: "cái"}, NAME = {dai: "Dài", dien_tich: "Diện tích", dem: "Đếm"};
  const el = (t, a = {}, ...kids) => { const e = document.createElement(t); for (const [k, v] of Object.entries(a)) k in e && k !== "list" ? e[k] = v : e.setAttribute(k, v); e.append(...kids); return e; };
  const sv = (t, a) => { const e = document.createElementNS(NS, t); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); return e; };
  const num = v => v.toLocaleString("vi-VN", {minimumFractionDigits: 2, maximumFractionDigits: 2});
  let S = {conds: [], marks: [], cal: null}, active = null, minus = false, draft = null, hover = null, calibrating = false;
  /* Vẽ thêm ống: mượn đúng cách bấm điểm của đo tay, nét vẽ xong giao cho trang chứ không nằm trong hạng mục đo tay. */
  const ROUTE = "\u0001ong"; let route = null;
  const cur = () => active === ROUTE ? route : S.conds.find(x => x.id === active);
  const store = () => "lpspec-do-tay:" + o.key();
  const save = () => { try { localStorage.setItem(store(), JSON.stringify(S)); } catch (e) { /* trình duyệt chặn lưu */ } };
  const mpp = () => S.cal || o.scale();
  const defs = sv("defs", {}), layer = sv("g", {}), temp = sv("g", {"pointer-events": "none"}); o.svg.append(defs, layer, temp);

  const len = p => p.slice(1).reduce((a, q, i) => a + Math.hypot(q[0] - p[i][0], q[1] - p[i][1]), 0);
  const area = p => Math.abs(p.reduce((a, q, i) => { const r = p[(i + 1) % p.length]; return a + q[0] * r[1] - r[0] * q[1]; }, 0)) / 2;
  const value = m => { const c = S.conds.find(x => x.id === m.c), k = mpp(); return (m.minus ? -1 : 1) * (c.kind === "dai" ? len(m.pts) * k : c.kind === "dien_tich" ? area(m.pts) * k * k : 1); };
  const total = id => S.marks.filter(m => m.c === id).reduce((a, m) => a + value(m), 0);

  function draw() {
    const w = o.view() / 900;
    defs.replaceChildren(...S.conds.map(c => { const p = sv("pattern", {id: "hatch-" + c.id, width: 8, height: 8, patternUnits: "userSpaceOnUse"}); p.append(sv("path", {d: HATCH[c.hatch], stroke: c.color, "stroke-width": 1.2, fill: "none"})); return p; }));
    layer.replaceChildren(...S.marks.map((m, i) => {
      const c = S.conds.find(x => x.id === m.c), d = "M" + m.pts.map(p => p.join(" ")).join("L"); let e;
      if (c.kind === "dem") e = sv("circle", {cx: m.pts[0][0], cy: m.pts[0][1], r: 6, fill: m.minus ? "#FFFFFF" : c.color, "fill-opacity": .75, stroke: c.color, "stroke-width": 1.5});
      else if (c.kind === "dai") e = sv("path", {d, fill: "none", stroke: c.color, "stroke-width": 4, "stroke-opacity": .75, "stroke-dasharray": m.minus ? "4 4" : "none"});
      else e = sv("path", {d: d + "Z", fill: m.minus ? "#FFFFFF" : `url(#hatch-${c.id})`, "fill-opacity": m.minus ? .8 : 1, stroke: c.color, "stroke-width": 1.8, "stroke-dasharray": m.minus ? "4 4" : "none"});
      e.setAttribute("class", "hand"); const t = sv("title", {}); t.textContent = `${c.name}: ${num(value(m))} ${UNIT[c.kind]}${m.minus ? " (trừ)" : ""}. Bấm để xoá khi không vẽ.`; e.append(t);
      e.addEventListener("click", ev => { if (active || calibrating) return; ev.stopPropagation(); S.marks.splice(i, 1); save(); draw(); panel(); }); return e;
    }));
    const kids = [];
    if (draft && draft.length) {
      const c = calibrating ? {color: "#D00000", kind: "dai"} : cur(), pts = hover ? [...draft, hover] : draft;
      kids.push(sv("path", {d: "M" + pts.map(p => p.join(" ")).join("L") + (c.kind === "dien_tich" && pts.length > 2 ? "Z" : ""), fill: c.kind === "dien_tich" ? c.color : "none", "fill-opacity": .12, stroke: c.color, "stroke-width": 2 * w}));
      kids.push(...draft.map(p => sv("circle", {cx: p[0], cy: p[1], r: 3 * w, fill: c.color})));
      const k = active === ROUTE ? o.scale() : mpp(), text = c.kind === "dien_tich" ? (pts.length > 2 ? num(area(pts) * k * k) + " m²" : "") : num(len(pts) * k) + " m", q = pts[pts.length - 1];
      const t = sv("text", {x: q[0] + 10 * w, y: q[1] - 8 * w, "font-size": 15 * w, "font-weight": 600, fill: c.color, stroke: "#FFFFFF", "stroke-width": 3 * w, "paint-order": "stroke"}); t.textContent = text; kids.push(t);
    }
    temp.replaceChildren(...kids);
  }

  function panel() {
    const rows = S.conds.map(c => {
      const on = c.id === active, swatch = sv("svg", {width: 22, height: 16}); swatch.append(sv("rect", {width: 22, height: 16, rx: 2, fill: "#FFFFFF"}), sv("rect", {x: 2, y: 2, width: 18, height: 12, fill: c.kind === "dien_tich" ? `url(#hatch-${c.id})` : c.color, "fill-opacity": .85}));
      return el("div", {className: "cond"}, el("button", {ariaPressed: String(on), title: "Chọn hạng mục này rồi bấm lên bản vẽ", onclick: () => pick(on ? null : c.id)}, swatch, " " + c.name),
        el("span", {className: "v"}, `${c.kind === "dem" ? Math.round(total(c.id)) : num(total(c.id))} ${UNIT[c.kind]}`), el("button", {ariaLabel: "Xoá hạng mục " + c.name, title: "Xoá hạng mục", onclick: () => { if (S.marks.some(m => m.c === c.id) && !confirm(`Xoá hạng mục "${c.name}" và các nét đo của nó?`)) return; S.marks = S.marks.filter(m => m.c !== c.id); S.conds = S.conds.filter(x => x !== c); if (on) pick(null); save(); draw(); panel(); }}, "×"));
    });
    const name = el("input", {type: "text", placeholder: "Tên hạng mục", ariaLabel: "Tên hạng mục", id: "hmName"}), kind = el("select", {ariaLabel: "Kiểu đo", id: "hmKind"}, ...Object.entries(NAME).map(([k, v]) => new Option(`${v} (${UNIT[k]})`, k)));
    const add = () => { const n = S.conds.length, c = {id: Date.now().toString(36) + n, name: name.value.trim() || `${NAME[kind.value]} ${n + 1}`, kind: kind.value, color: COLORS[n % COLORS.length], hatch: Object.keys(HATCH)[n % 5]}; S.conds.push(c); save(); pick(c.id); };
    name.addEventListener("keydown", e => { if (e.key === "Enter") add(); });
    const src = S.cal ? `Tỉ lệ người hiệu chỉnh: 1 pt = ${(S.cal * 1000).toFixed(2)} mm` : "Tỉ lệ lấy từ kích thước ghi trên bản vẽ";
    o.host.replaceChildren(el("p", {className: "sub"}, "Thêm hạng mục, bấm lên bản vẽ từng điểm. Enter hoặc bấm đúp để kết thúc, Backspace bỏ điểm vừa chấm, Esc huỷ, giữ Shift để đi thẳng ngang hoặc dọc."),
      ...rows, el("div", {className: "row"}, name, kind, el("button", {id: "hmAdd", onclick: add}, "Thêm")),
      el("div", {className: "row"}, el("button", {id: "hmMinus", ariaPressed: String(minus), title: "Nét đo tiếp theo bị trừ khỏi tổng", onclick: () => { minus = !minus; panel(); }}, "Trừ"),
        el("button", {id: "hmCal", ariaPressed: String(calibrating), title: "Bấm hai điểm có khoảng cách đã biết", onclick: () => { pick(null); calibrating = true; draft = []; panel(); }}, "Hiệu chỉnh tỉ lệ"), ...(S.cal ? [el("button", {onclick: () => { S.cal = null; save(); draw(); panel(); }}, "Về tỉ lệ bản vẽ")] : []), el("button", {id: "hmCsv", disabled: !S.marks.length, onclick: csv}, "Xuất CSV")),
      el("p", {className: "sub"}, calibrating ? "Bấm hai điểm có khoảng cách đã biết." : src));
  }
  function csv() {
    const q = v => `"${String(v).replace(/"/g, '""')}"`, rows = [["Tờ", "Hạng mục", "Kiểu", "Giá trị", "Đơn vị", "Trừ"], ...S.marks.map(m => { const c = S.conds.find(x => x.id === m.c); return [o.name(), c.name, NAME[c.kind], num(value(m)), UNIT[c.kind], m.minus ? "trừ" : ""]; }), ...S.conds.map(c => [o.name(), c.name, "TỔNG", num(total(c.id)), UNIT[c.kind], ""])];
    const a = el("a", {href: URL.createObjectURL(new Blob(["\ufeff" + rows.map(r => r.map(q).join(";")).join("\r\n")], {type: "text/csv"})), download: "do-tay.csv"}); a.click();
  }
  function pick(id) { active = id; calibrating = false; draft = id ? [] : null; hover = null; o.svg.classList.toggle("measure", !!id); draw(); panel(); if (o.state) o.state(id === ROUTE); }
  function finish() {
    if (calibrating) {
      if (!draft || draft.length < 2) return;
      const pt = len(draft.slice(0, 2)), v = prompt("Khoảng cách thật giữa hai điểm, tính bằng mm:"), mm = v && +v.replace(",", ".");
      if (mm > 0 && pt > 0) { S.cal = mm / 1000 / pt; save(); }
      calibrating = false; draft = null; draw(); panel(); return;
    }
    const c = cur(); if (!c || !draft) return;
    if (active === ROUTE) { const pts = draft; draft = []; hover = null; if (pts.length > (c.kind === "dem" ? 0 : 1)) c.done(pts); draw(); return; }
    if (draft.length >= (c.kind === "dien_tich" ? 3 : c.kind === "dai" ? 2 : 1)) S.marks.push({c: c.id, pts: draft, minus});
    draft = []; hover = null; save(); draw(); panel();
  }
  const point = e => { let p = o.at(e.clientX, e.clientY); if (e.shiftKey && draft && draft.length) { const q = draft[draft.length - 1]; p = Math.abs(p[0] - q[0]) > Math.abs(p[1] - q[1]) ? [p[0], q[1]] : [q[0], p[1]]; } return p.map(v => Math.round(v * 100) / 100); };
  const busy = () => active || calibrating;
  let down = null, lastDem = {t: 0, x: 0, y: 0};
  /* Bắt ở pha capture: đang đo thì bấm là chấm điểm, kéo vẫn là di chuyển tờ. */
  o.svg.addEventListener("pointerdown", e => { down = busy() && !e.button ? [e.clientX, e.clientY] : null; }, true);
  o.svg.addEventListener("pointerup", e => {
    if (!down) return; const moved = Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4; down = null; if (moved) return;
    e.stopImmediatePropagation(); o.release();
    if (!calibrating && cur().kind === "dem") {            // bấm đúp vẫn là một cái
      const twice = e.timeStamp - lastDem.t < 500 && Math.hypot(e.clientX - lastDem.x, e.clientY - lastDem.y) < 5; lastDem = {t: e.timeStamp, x: e.clientX, y: e.clientY}; if (twice) return;
    }
    const p = point(e), last = draft[draft.length - 1]; if (last && Math.hypot(p[0] - last[0], p[1] - last[1]) < 0.01) return;
    draft.push(p); const c = cur();
    if (calibrating ? draft.length === 2 : c.kind === "dem") finish(); else draw();
  }, true);
  o.svg.addEventListener("pointermove", e => { if (busy() && draft && draft.length) { hover = point(e); draw(); } }, true);
  o.svg.addEventListener("dblclick", e => { if (busy()) { e.stopImmediatePropagation(); finish(); } }, true);
  document.addEventListener("keydown", e => {
    if (!busy() || /INPUT|SELECT|TEXTAREA/.test(e.target.tagName)) return;
    if (e.key === "Enter") finish(); else if (e.key === "Escape") { if (draft && draft.length) draft = []; else pick(null); draw(); } else if (e.key === "Backspace") { draft.pop(); draw(); } else return;
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  const load = () => { S = {conds: [], marks: [], cal: null}; try { const j = JSON.parse(localStorage.getItem(store())); if (j && j.conds) S = j; } catch (e) { /* chưa đo gì */ } pick(null); };
  load();
  return {load, draw, busy, stop: () => pick(null), route: (color, done, kind = "dai") => { route = {id: ROUTE, kind, color, done}; pick(ROUTE); }, totals: () => S.conds.map(c => ({name: c.name, kind: c.kind, value: total(c.id), unit: UNIT[c.kind]}))};
}
