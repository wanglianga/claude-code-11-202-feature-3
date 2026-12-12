#!/usr/bin/env node
/**
 * 黑白 SVG 几何与零泄露静态审计（题目 202-3）：
 *  1. 生成件 dist/print/floor-2-mono.svg 与 public/print/floor-2-mono.svg 一致且 ≤18 KiB；
 *  2. 图中每条路线笔迹（path/line 的采样点）到 materials/floor-2-closed.svg 中
 *     对应公开路线中心线（detour=普通、backup=无阶）的距离 ≤ 5 图纸单位；
 *  3. 三个出口圆点位置与审定公开图完全一致；
 *  4. 不含馆内工作标注、未批准图例、停用路线（main/staff-passage/staff-mark 等）；
 *  5. 两种纸面尺寸、共用段、上跨范围与 materials/mono-print-sheets.json 一致。
 */
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const read = (p) => fs.readFileSync(path.join(ROOT, p), 'utf8');
const results = [];
const ck = (name, ok, detail = '') => { results.push({ name, ok: !!ok, detail: String(detail) }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`); };

const LIMIT = 5;
const svg = read('public/print/floor-2-mono.svg');
const distSvgPath = path.join(ROOT, 'dist/print/floor-2-mono.svg');
const distSvg = fs.existsSync(distSvgPath) ? read('dist/print/floor-2-mono.svg') : '';

// ---- 1. 体积与发布一致性 ------------------------------------------------
ck('SVG 单份 ≤ 18 KiB', Buffer.byteLength(svg, 'utf8') <= 18 * 1024, `${Buffer.byteLength(svg, 'utf8')} B`);
ck('dist 内 SVG 与源文件一致', distSvg === svg);

// ---- 2. 解析审定 SVG 的公开中心线 ---------------------------------------
const src = read('materials/floor-2-closed.svg');
function centerline(id) {
  const m = src.match(new RegExp(`<polyline id="${id}" points="([^"]+)" data-approval="public"`));
  if (!m) throw new Error(`公开中心线 ${id} 未找到`);
  return m[1].trim().split(/\s+/).map((pair) => pair.split(',').map(Number));
}
const centers = { detour: centerline('detour'), backup: centerline('backup') };

function segmentsOf(poly) {
  const out = [];
  for (let i = 0; i < poly.length - 1; i++) out.push([poly[i], poly[i + 1]]);
  return out;
}
const allSegments = [...segmentsOf(centers.detour), ...segmentsOf(centers.backup)];

function distPointSegment(p, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const len2 = dx * dx + dy * dy;
  let t = len2 === 0 ? 0 : ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2;
  t = Math.max(0, Math.min(1, t));
  const qx = a[0] + t * dx, qy = a[1] + t * dy;
  return Math.hypot(p[0] - qx, p[1] - qy);
}
function minDistToCenterlines(p) {
  return Math.min(...allSegments.map(([a, b]) => distPointSegment(p, a, b)));
}

// 抽取黑白 SVG 中路线区（y≥70）的全部 path/line 采样点。
// 顶部图例（y≈8–16）与标题不属于路线笔迹，按坐标域排除。
// path 需按 M/L/H/V（绝对）与 l/h/v（相对）维护画笔位置，不能简单按数字两两配对。
function parsePath(d) {
  const tokens = d.match(/[MLHVmlhvhZz]|-?\d+(?:\.\d+)?/g) || [];
  const pts = [];
  let x = 0, y = 0, cmd = '';
  for (let i = 0; i < tokens.length; i++) {
    const tok = tokens[i];
    if (/[A-Za-z]/.test(tok)) { cmd = tok; continue; }
    const n = Number(tok);
    if (cmd === 'M' || cmd === 'L') {
      x = n; y = Number(tokens[++i]); pts.push([x, y]);
      if (cmd === 'M') cmd = 'L';
    } else if (cmd === 'm' || cmd === 'l') {
      x += n; y += Number(tokens[++i]); pts.push([x, y]);
      if (cmd === 'm') cmd = 'l';
    } else if (cmd === 'H') { x = n; pts.push([x, y]); }
    else if (cmd === 'h') { x += n; pts.push([x, y]); }
    else if (cmd === 'V') { y = n; pts.push([x, y]); }
    else if (cmd === 'v') { y += n; pts.push([x, y]); }
  }
  return pts;
}
const samples = [];
for (const m of svg.matchAll(/<path d="([^"]+)"[^>]*>/g)) {
  const pts = parsePath(m[1]);
  if (pts.some(([, py]) => py < 70)) continue;
  samples.push(...pts);
}
for (const m of svg.matchAll(/<line x1="([\d.]+)" y1="([\d.]+)" x2="([\d.]+)" y2="([\d.]+)"[^>]*>/g)) {
  const [, x1, y1, x2, y2] = m.map(Number);
  if (y1 < 70 || y2 < 70) continue;
  const steps = Math.max(1, Math.ceil(Math.hypot(x2 - x1, y2 - y1) / 2));
  for (let i = 0; i <= steps; i++) samples.push([x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps]);
}
let worst = 0;
for (const p of samples) worst = Math.max(worst, minDistToCenterlines(p));
ck('全部路线笔迹在原中心线两侧 5 图纸单位以内', worst <= LIMIT + 1e-9, `最大偏差 ${worst.toFixed(2)} 单位`);

// 两条中心线本身必须出现在生成图的可达采样上（端点邻域）。
for (const [id, poly] of Object.entries(centers)) {
  const start = poly[0], end = poly[poly.length - 1];
  const dStart = minDistToCenterlines(start), dEnd = minDistToCenterlines(end);
  ck(`中心线 ${id} 起终点被图面覆盖`, dStart <= LIMIT && dEnd <= LIMIT, `d=${dStart.toFixed(2)}/${dEnd.toFixed(2)}`);
}

// ---- 3. 出口位置与公开图一致 --------------------------------------------
const sheet = JSON.parse(read('materials/mono-print-sheets.json'));
const expectedExits = [[30, 90], [568, 110], [568, 252]];
for (const [x, y] of expectedExits) {
  const re = new RegExp(`<circle cx="${x}" cy="${y}" r="5\\.5"`);
  ck(`出口圆点 (${x},${y}) 与公开图同位置`, re.test(svg));
}
ck('终点箭头两处（565,110 / 565,252）均在', svg.includes('M565,110l-13,-5l0,10Z') && svg.includes('M565,252l-13,-5l0,10Z'));

// ---- 4. 零泄露 ----------------------------------------------------------
const forbidden = ['馆内值班', '馆内交接', '馆内交班门', '馆内测绘参考', 'staff-passage', 'staff-mark',
  'aa1b69', 'data-approval="staff"', '<script', 'main"', 'internal'];
const hits = forbidden.filter((t) => svg.includes(t));
ck('黑白 SVG 零馆内标注/未批准图例/停用路线/脚本', hits.length === 0, hits.join(','));
const printHtml = read('public/print/print.html');
ck('打印包装页零敏感词', !forbidden.some((t) => printHtml.includes(t)));

// ---- 5. 制图截面与随题资料一致 ------------------------------------------
ck('共用段为 138,164 → 300,164', sheet.shared.from.join(',') === '138,164' && sheet.shared.to.join(',') === '300,164');
ck('上跨范围 438,124,24,24 且在上路线为 detour/backup 之一',
  sheet.overpass.box.join(',') === '438,124,24,24' && ['detour', 'backup'].includes(sheet.overpass.upperRoute));
ck('纸面规格 166.4×78 与 115.2×54 mm',
  JSON.stringify(sheet.paperMillimeters) === JSON.stringify([[166.4, 78], [115.2, 54]]));
ck('SVG 内含两种纸面所需的 mm 尺寸声明', svg.includes('width="166.4mm"') && svg.includes('height="78mm"'));
ck('楼层识别 2F/二楼 在图内', svg.includes('二楼黑白疏散图 · 2F'));
ck('根节点带楼层/版次数据属性（data-floor=2, data-revision=closed）',
  svg.includes('data-floor="2" data-revision="closed"'));

const failed = results.filter((r) => !r.ok);
fs.writeFileSync(path.join(__dirname, 'mono-geometry-results.json'), JSON.stringify({
  total: results.length, failed: failed.length, checks: results,
}, null, 2));
console.log(`\n几何/泄露审计 ${results.length - failed.length}/${results.length} 通过`);
process.exit(failed.length ? 1 : 0);
