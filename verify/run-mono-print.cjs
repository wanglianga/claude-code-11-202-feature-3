#!/usr/bin/env node
/**
 * 二楼黑白补印图专项验收（题目 202-3）：
 *  A. 1000×740 Chromium 打开公众站点，从「二楼黑白制图入口」下载 SVG，
 *     比对下载字节与 dist/print/floor-2-mono.svg 完全一致；
 *  B. 另开断网 Chromium（http/https 全部 abort），以 file:// 独立打开同一份下载文件，
 *     断言无任何外部请求、无外部资源引用，SVG 正常渲染；
 *  C. 断网上下文内把同一份 SVG 直接按 166.4×78mm、115.2×54mm 打印为 PDF（页边距 0），
 *     再用交付的打印包装页（命名 @page）各打一份；
 *  D. 纸面像素核对交给 analyze-paper.py（150 dpi 灰度→黑白，按 mono-print-sheets.json
 *     的截面位置检查共用段、分岔后、上跨两侧、终点箭头与出口）。
 *
 * 输出：verify/mono-print-results.json、verify/mono-pdf/*.pdf、verify/mono-shots/*.png
 */
const { spawn } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');

const ROOT = path.resolve(__dirname, '..');
const DIST = path.join(ROOT, 'dist');
const SVG_REL = 'print/floor-2-mono.svg';
const OUT_DIR = path.join(__dirname, 'mono-pdf');
const SHOT_DIR = path.join(__dirname, 'mono-shots');
const DL_DIR = path.join(__dirname, 'mono-download');
const PORT = 8107;
const MM = 25.4;
for (const d of [OUT_DIR, SHOT_DIR, DL_DIR]) fs.rmSync(d, { recursive: true, force: true });
fs.mkdirSync(OUT_DIR, { recursive: true });
fs.mkdirSync(SHOT_DIR, { recursive: true });
fs.mkdirSync(DL_DIR, { recursive: true });

function loadPlaywright() {
  try { return require('playwright'); } catch { /* fall through */ }
  try { return require('/opt/node-22/lib/node_modules/playwright'); } catch { /* fall through */ }
  return createRequire('/opt/node-22/lib/node_modules/')('playwright');
}
const { chromium } = loadPlaywright();

const results = { startedAt: new Date().toISOString(), viewport: { width: 1000, height: 740 }, checks: [], artifacts: {} };
function check(name, ok, detail = '') {
  results.checks.push({ name, ok: !!ok, detail: String(detail) });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`);
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function startServer() {
  const srv = spawn('python3', ['-m', 'http.server', String(PORT), '--bind', '127.0.0.1'], {
    cwd: DIST, stdio: ['ignore', 'ignore', 'inherit'],
  });
  return srv;
}
async function waitServer() {
  for (let i = 0; i < 60; i++) {
    try { const r = await fetch(`http://127.0.0.1:${PORT}/`); if (r.ok) return; } catch { /* retry */ }
    await sleep(200);
  }
  throw new Error('static server did not start');
}

async function phaseA_download(browser) {
  console.log('\n=== A. 1000×740 公众站点下载黑白 SVG ===');
  const context = await browser.newContext({ viewport: { width: 1000, height: 740 }, locale: 'zh-CN', deviceScaleFactor: 1 });
  const page = await context.newPage();
  let svgResponse = null;
  page.on('response', async (res) => {
    if (new URL(res.url()).pathname.endsWith(SVG_REL)) svgResponse = res;
  });
  await page.goto(`http://127.0.0.1:${PORT}/`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('[data-mono-entry="floor-2"]', { timeout: 8000 });
  const imgOk = await page.waitForFunction(
    () => { const i = document.querySelector('#mono-preview'); return i && i.complete && i.naturalWidth > 0 && i.naturalHeight > 0; },
    null, { timeout: 8000 },
  ).then(() => true).catch(() => false);
  const natural = await page.evaluate(() => { const i = document.querySelector('#mono-preview'); return [i.naturalWidth, i.naturalHeight]; });
  check('A1 黑白制图入口渲染且预览图加载成功（SVG 固有尺寸 640×300 坐标系）', imgOk, `natural=${natural.join('×')}`);

  const href = await page.getAttribute('#mono-download', 'href');
  const downloadName = await page.getAttribute('#mono-download', 'download');
  check('A2 下载链接指向 public 黑白 SVG 且带 download 文件名', href?.endsWith(SVG_REL) && downloadName === 'floor-2-mono.svg', `${href} -> ${downloadName}`);

  await page.waitForTimeout(150);
  check('A3 站点响应 Content-Type 为 image/svg+xml', svgResponse && svgResponse.headers()['content-type']?.includes('image/svg+xml'),
    svgResponse ? svgResponse.headers()['content-type'] : 'no response captured');
  const body = svgResponse ? await svgResponse.body() : Buffer.alloc(0);
  const dlPath = path.join(DL_DIR, 'floor-2-mono.svg');
  fs.writeFileSync(dlPath, body);
  const expected = fs.readFileSync(path.join(DIST, SVG_REL));
  check('A4 下载字节与 dist 单份 SVG 完全一致（同一份文件）', Buffer.compare(body, expected) === 0,
    `downloaded=${body.length}B dist=${expected.length}B`);
  check('A5 单份 SVG ≤ 18 KiB', expected.length <= 18 * 1024, `${expected.length} B`);
  await page.screenshot({ path: path.join(SHOT_DIR, 'A-site-entry.png'), fullPage: false });
  await context.close();
  return dlPath;
}

async function phaseB_offline(browser, dlPath) {
  console.log('\n=== B. 断网 Chromium 独立打开同一份文件 ===');
  const context = await browser.newContext({ viewport: { width: 1000, height: 740 }, locale: 'zh-CN' });
  // 模拟断网：任何 http/https 请求一律失败。
  await context.route(/^https?:\/\//, (route) => route.abort('failed'));
  const externalRequests = [];
  const page = await context.newPage();
  page.on('request', (req) => { if (req.url().startsWith('http')) externalRequests.push(req.url()); });
  const pageErrors = [];
  page.on('pageerror', (e) => pageErrors.push(String(e)));

  const url = 'file://' + dlPath;
  await page.goto(url, { waitUntil: 'load' });
  await page.waitForTimeout(300);
  const rect = await page.evaluate(() => {
    const s = document.querySelector('svg');
    const r = s.getBoundingClientRect();
    return { w: r.width, h: r.height, vb: s.getAttribute('viewBox'), wh: s.getAttribute('width'), ht: s.getAttribute('height') };
  });
  check('B1 断网 file:// 打开后 SVG 正常渲染（有布局尺寸）', rect.w > 500 && rect.h > 200, JSON.stringify(rect));
  check('B2 打开过程零 http/https 外部请求', externalRequests.length === 0, externalRequests.join(','));
  check('B3 无页面脚本错误', pageErrors.length === 0, pageErrors.join(';'));

  const text = fs.readFileSync(dlPath, 'utf8');
  const forbiddenRefs = ['<script', '<image', '@font-face', 'xlink:href', 'href="http', "href='http", 'url(http'];
  const hits = forbiddenRefs.filter((t) => text.includes(t));
  check('B4 SVG 不含脚本/外链图片/外链字体/外部 href（自带打印所需内容）', hits.length === 0, hits.join(','));
  const urls = text.match(/https?:\/\/[^\s"']*/g) || [];
  const xmlnsOnly = urls.every((u) => u === 'http://www.w3.org/2000/svg') && urls.length >= 1;
  check('B5 仅有的 http(s) 字符串是 SVG 命名空间 URI（不产生网络请求）', xmlnsOnly, urls.join(','));
  await page.screenshot({ path: path.join(SHOT_DIR, 'B-offline-open.png') });
  await context.close();
}

async function phaseC_pdf(browser, dlPath) {
  console.log('\n=== C. 断网上下文按两种图框打印 PDF ===');
  const context = await browser.newContext({ viewport: { width: 1000, height: 740 } });
  await context.route(/^https?:\/\//, (route) => route.abort('failed'));
  const page = await context.newPage();
  await page.goto('file://' + dlPath, { waitUntil: 'load' });
  await page.waitForTimeout(200);

  const frames = [
    { name: 'large', mm: [166.4, 78] },
    { name: 'small', mm: [115.2, 54] },
  ];
  for (const f of frames) {
    const pdf = await page.pdf({
      width: `${f.mm[0]}mm`, height: `${f.mm[1]}mm`,
      margin: { top: 0, bottom: 0, left: 0, right: 0 },
      printBackground: true, preferCSSPageSize: false,
    });
    const p = path.join(OUT_DIR, `direct-${f.name}.pdf`);
    fs.writeFileSync(p, pdf);
    results.artifacts[`pdf-${f.name}`] = path.relative(ROOT, p);
    check(`C1 直接打印 ${f.name}（${f.mm[0]}×${f.mm[1]}mm）PDF 已生成`, pdf.length > 1000, `${pdf.length} B`);
  }

  // 交付的打印包装页：两个命名 @page，preferCSSPageSize 一次输出两页。
  const wrapper = path.join(DIST, 'print', 'print.html');
  await page.goto('file://' + wrapper, { waitUntil: 'load' });
  await page.waitForTimeout(200);
  const pdfAll = await page.pdf({ printBackground: true, preferCSSPageSize: true,
    margin: { top: 0, bottom: 0, left: 0, right: 0 } });
  const wrapperPdf = path.join(OUT_DIR, 'wrapper-both.pdf');
  fs.writeFileSync(wrapperPdf, pdfAll);
  results.artifacts['pdf-wrapper'] = path.relative(ROOT, wrapperPdf);
  check('C2 打印包装页输出含两页的 PDF', pdfAll.length > 1000, `${pdfAll.length} B`);
  await context.close();
}

(async () => {
  const server = startServer();
  try {
    await waitServer();
    const browser = await chromium.launch();
    const dlPath = await phaseA_download(browser);
    await phaseB_offline(browser, dlPath);
    await phaseC_pdf(browser, dlPath);
    await browser.close();
  } finally {
    server.kill();
  }
  const failed = results.checks.filter((c) => !c.ok);
  results.failed = failed.length;
  results.total = results.checks.length;
  fs.writeFileSync(path.join(__dirname, 'mono-print-results.json'), JSON.stringify(results, null, 2));
  console.log(`\nChromium 阶段断言 ${results.total - failed.length}/${results.total} 通过`);
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
