// Browser stress for Ledger Review. Synthetic data only. Starts its own app.py instances on free ports.
// Needs Node 18+, Playwright with Chromium (`npm install --no-save playwright`, `npx playwright install chromium`), Tesseract, and Python with Pillow.
// Usage: node eval/app-stress/browser_stress.js     (set PYTHON=path\to\python.exe if `python3`/`python` is not the right one)
const { chromium } = require('playwright');
const fs = require('fs'), os = require('os'), path = require('path'), net = require('net'), zlib = require('zlib'), crypto = require('crypto');
const { spawn, execFileSync } = require('child_process');
const HERE = __dirname, ROOT = path.resolve(HERE, '..', '..'), SHOTS = path.join(ROOT, 'eval', 'screenshots');
const PY = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const checks = [];
const check = (id, severity, name, expected, observed, ok) => {
  const status = ok === null ? 'INFO' : ok ? 'PASS' : 'FAIL'; checks.push({ id, status, severity, check: name, expected, observed });
  console.log(`${status.padEnd(4)} [${severity.padEnd(6)}] ${id.padEnd(3)} ${name} -> ${JSON.stringify(observed).slice(0, 170)}`);
};
const freePort = () => new Promise(r => { const s = net.createServer().listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => r(p)); }); });
async function startServer(env = {}) {
  const port = await freePort();
  const proc = spawn(PY, [path.join(ROOT, 'app.py'), '--port', String(port)], { cwd: ROOT, env: { ...process.env, ...env }, stdio: 'ignore' });
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 150; i++) { try { if ((await fetch(base + '/')).ok) return { base, proc }; } catch { } await new Promise(r => setTimeout(r, 100)); }
  throw Error('app.py did not start');
}
function bigPng(w, h) { // incompressible PNG over 10 MB but far under 20 MP
  const T = []; for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; T[n] = c >>> 0; }
  const crc = b => { let c = 0xffffffff; for (const x of b) c = T[(c ^ x) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
  const chunk = (t, d) => { const l = Buffer.alloc(4); l.writeUInt32BE(d.length); const td = Buffer.concat([Buffer.from(t), d]); const c = Buffer.alloc(4); c.writeUInt32BE(crc(td)); return Buffer.concat([l, td, c]); };
  const ih = Buffer.alloc(13); ih.writeUInt32BE(w, 0); ih.writeUInt32BE(h, 4); ih[8] = 8; ih[9] = 2;
  const raw = crypto.randomBytes((w * 3 + 1) * h); for (let y = 0; y < h; y++) raw[y * (w * 3 + 1)] = 0;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ih), chunk('IDAT', zlib.deflateSync(raw, { level: 0 })), chunk('IEND', Buffer.alloc(0))]);
}
const statementDocs = (docs, lines) => Array.from({ length: docs }, (_, d) => ({ name: `stmt-${d}.png`, text: 'BANK STATEMENT\n' + Array.from({ length: lines }, (_, i) =>
  `${String(28 - (i % 20)).padStart(2, '0')} Nov 2026 UPI DEMOKART ${d}${i} Posted debit INR ${(100 + d * 1000 + i).toLocaleString('en-IN')}.${String(i % 100).padStart(2, '0')}`).join('\n') }));

(async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ledger-browser-'));
  execFileSync(PY, [path.join(HERE, 'fixtures.py'), tmp]);
  const def = await startServer(), omp = await startServer({ OMP_THREAD_LIMIT: '1' }), bad = await startServer({ TESSERACT_CMD: path.join(tmp, 'Tesseract-OCR', 'tesseract.exe') });
  const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  const chromiumVersion = browser.version();
  const page = async (base = def.base) => {
    const p = await browser.newPage({ viewport: { width: 390, height: 844 }, acceptDownloads: true });
    p.errors = []; p.on('pageerror', e => p.errors.push(String(e))); p.on('dialog', d => d.accept()); await p.goto(base); return p;
  };
  const settled = p => p.waitForFunction(() => !document.querySelector('#extract').disabled && /read\.|Could not|Failed|timed out/.test(document.querySelector('#status').textContent), null, { timeout: 400000 });
  const text = (p, sel) => p.textContent(sel);
  try {
    { // B0: port of eval/browser_test.py
      const p = await page(); const reqs = []; p.on('request', q => reqs.push(q.url()));
      await p.setInputFiles('#files', ['checkout.png', 'bank.png', 'overlap.png', 'partial.png', 'refund.png'].map(n => path.join(SHOTS, n)));
      await p.click('#extract'); await settled(p);
      const art = i => p.locator('#rows article').nth(i), n = await p.locator('#rows article').count();
      await art(2).getByRole('button', { name: 'Confirm row' }).click(); await art(3).getByRole('button', { name: 'Confirm row' }).click();
      await art(4).getByRole('button', { name: 'Confirm as distinct' }).click(); const blocked = await art(4).locator('p').last().textContent();
      await art(4).getByRole('button', { name: 'Exclude' }).click(); await art(5).getByRole('button', { name: 'Confirm row' }).click(); await art(6).getByRole('button', { name: 'Confirm row' }).click();
      const out = await p.inputValue('#out'), noScroll = await p.evaluate(() => document.documentElement.scrollWidth === innerWidth);
      const local = reqs.every(u => u.startsWith(def.base + '/') || u.startsWith('blob:' + def.base + '/'));
      check('B0', 'high', 'baseline smoke (port of eval/browser_test.py) at 390 px width', '7 rows, net ₹1692.75, duplicate blocked, local-only, no errors',
        { rows: n, net: (out.match(/Net posted outflow: ₹[\d.]+/) || [''])[0], duplicateBlocked: /matching posted row/.test(blocked), localOnly: local, noHorizontalScroll: noScroll, errors: p.errors },
        n === 7 && /₹1692\.75/.test(out) && /matching posted row/.test(blocked) && local && noScroll && !p.errors.length); await p.close();
    }
    { // B1
      const p = await page(); const good = fs.readFileSync(path.join(SHOTS, 'bank.png'));
      await p.setInputFiles('#files', [{ name: 'half-synced.png', mimeType: 'image/png', buffer: good.subarray(0, good.length >> 1) }, { name: 'bank.png', mimeType: 'image/png', buffer: good }]);
      await p.click('#extract'); await settled(p); const s = await text(p, '#status');
      check('B1', 'medium', 'truncated PNG in a batch: user sees an actionable message', 'message naming the file and the problem', { status: s, rows: await p.locator('#rows article').count() }, !/Failed to fetch/.test(s)); await p.close();
    }
    { // B2
      const p = await page();
      await p.setInputFiles('#files', [{ name: 'big-capture.png', mimeType: 'image/png', buffer: bigPng(2000, 1850) }, { name: 'empty.png', mimeType: 'image/png', buffer: Buffer.alloc(0) }]);
      await p.click('#extract'); await settled(p); const s = await text(p, '#status');
      check('B2', 'low', '11 MB screenshot: 413 message reaches the browser', '"Choose an image under 10 MB."', s, /big-capture\.png: Choose an image under 10 MB/.test(s));
      check('B3', 'low', '0-byte file gets an accurate message', 'not "under 10 MB"', s, !/empty\.png: Choose an image under 10 MB/.test(s)); await p.close();
    }
    { // B4
      const p = await page(); const t = Date.now();
      await p.setInputFiles('#files', [path.join(SHOTS, 'bank.png'), path.join(tmp, 'tall-statement.png'), path.join(SHOTS, 'refund.png')]);
      await p.click('#extract'); await settled(p);
      check('B4', 'medium', 'batch containing one 19.7 MP scrolling statement keeps rows from the other screenshots', 'rows for bank.png and refund.png',
        { seconds: (Date.now() - t) / 1000, status: await text(p, '#status'), rows: await p.locator('#rows article').count() }, (await p.locator('#rows article').count()) > 0); await p.close();
    }
    for (const [id, label, docs, lines] of [['B5', '12 phone statements', 12, 30], ['B6', '12 long statements', 12, 190]]) {
      const p = await page(); const t0 = Date.now();
      await p.evaluate(d => process(d, capture), statementDocs(docs, lines)); const renderMs = Date.now() - t0;
      const ms = await p.evaluate(() => { const r = []; for (let k = 0; k < 10; k++) { const b = document.querySelectorAll('#rows article')[k * 7].querySelector('button'); const t = performance.now(); b.click(); document.body.offsetHeight; r.push(performance.now() - t); } return r.sort((a, b) => a - b); });
      const n = await p.locator('#rows article').count();
      check(id, 'low', `${label} (${n} rows): Confirm click stays under 100 ms`, '< 100 ms', { initialRenderMs: renderMs, medianClickMs: Math.round(ms[5]), worstClickMs: Math.round(ms[9]), domNodes: await p.evaluate(() => document.getElementsByTagName('*').length) }, ms[5] < 100); await p.close();
    }
    { // B7: manual posted row + equal OCR row without a reference
      const p = await page();
      await p.evaluate(() => process([{ name: 'birch.png', text: 'BANK STATEMENT\nMerchant: Birch Digital\nPayment date: 2026-11-28\nPosted debit INR 95.00' }], capture));
      await p.click('#add'); const m = p.locator('#rows article').nth(1);
      for (const [lab, v] of [['Description', 'Second Birch debit (missed by OCR)'], ['Amount (INR)', '95.00'], ['Date', '2026-11-28']]) { await m.getByLabel(lab).fill(v); await m.getByLabel(lab).dispatchEvent('change'); }
      await m.getByLabel('Evidence type').selectOption('posted_debit');
      await p.locator('#rows article').nth(1).getByRole('button', { name: 'Confirm row' }).click();
      await p.locator('#rows article').nth(0).getByRole('button', { name: 'Confirm row' }).click(); await p.waitForTimeout(300);
      const msg = await p.locator('#rows article').nth(0).locator('p.warn').last().textContent();
      check('B7', 'medium', 'after confirming a manual ₹95 posted row, confirming the equal OCR row gives feedback (block or confirm)', 'no page error; row confirmed or a message shown',
        { summary: await text(p, '#summary'), rowMessage: msg, pageErrors: p.errors }, !p.errors.length && (/2 confirmed/.test(await text(p, '#summary')) || !!msg)); await p.close();
    }
    { // B8: hostile file name / OCR text
      const p = await page(); let alerted = false; p.on('dialog', () => { alerted = true; });
      await p.evaluate(n => process([{ name: n, text: 'BANK STATEMENT\nMerchant: <script>alert(2)</script>\nTransaction ID: X|Y\nPosted debit INR 10.00 [click](javascript:alert(3)) | injected | cells' }], capture), '<img src=x onerror=alert(1)>|pipe\nnewline.png');
      await p.locator('#rows article').nth(0).getByRole('button', { name: 'Confirm row' }).click();
      const out = await p.inputValue('#out'); const cells = out.split('\n').filter(l => l.startsWith('| ') && !l.startsWith('| Date')).map(l => l.split(/(?<!\\)\|/).length - 2);
      check('B8', 'high', 'hostile file name and OCR text: no script runs, Markdown table keeps 6 columns', 'no dialog, 6 cells', { scriptRan: alerted, cellsPerRow: cells, errors: p.errors }, !alerted && !p.errors.length && cells.every(c => c === 6));
      check('B9', 'low', 'OCR text cannot place a live link in the exported Markdown', 'no "](javascript:" in export', /\]\(javascript:/.test(out), !/\]\(javascript:/.test(out)); await p.close();
    }
    { // B10: races
      const p = await page();
      await p.setInputFiles('#files', ['checkout.png', 'bank.png', 'overlap.png', 'partial.png'].map(n => path.join(SHOTS, n)));
      await p.click('#extract'); await p.waitForTimeout(150); await p.click('#reset');
      await p.waitForFunction(() => !document.querySelector('#extract').disabled, null, { timeout: 60000 }); await p.waitForTimeout(1500);
      const afterReset = await p.locator('#rows article').count();
      await p.setInputFiles('#files', ['checkout.png', 'bank.png'].map(n => path.join(SHOTS, n))); await p.click('#extract'); await p.waitForTimeout(100); await p.click('#demo');
      await p.waitForFunction(() => !document.querySelector('#extract').disabled, null, { timeout: 60000 }); await p.waitForTimeout(1500);
      const afterDemo = await p.locator('#rows article').count();
      check('B10', 'medium', 'Clear / synthetic demo while OCR is in flight: no stale rows', 'reset 0 rows, demo 4 rows', { afterReset, afterDemo, errors: p.errors }, afterReset === 0 && afterDemo === 4 && !p.errors.length); await p.close();
    }
    { // B11: keyboard focus after Confirm
      const p = await page(); await p.click('#demo'); await p.waitForFunction(() => document.querySelectorAll('#rows article').length === 4);
      await p.locator('#rows article').nth(0).getByRole('button', { name: 'Confirm row' }).focus(); await p.keyboard.press('Enter');
      const active = await p.evaluate(() => document.activeElement.tagName);
      check('B11', 'low', 'keyboard focus stays in the review list after Confirm (Enter)', 'focus inside #rows', active, active !== 'BODY'); await p.close();
    }
    { // B12: wrong TESSERACT_CMD as the user sees it
      const p = await page(bad.base); await p.setInputFiles('#files', [path.join(SHOTS, 'bank.png')]); await p.click('#extract'); await settled(p);
      const s = await text(p, '#status');
      check('B12', 'medium', 'wrong TESSERACT_CMD: UI shows the setup help, not a network error', 'mentions Tesseract', s, /Tesseract/.test(s)); await p.close();
    }
    for (const [id, label, srv, sev] of [['B13', 'default environment', def, 'high'], ['B14', 'OMP_THREAD_LIMIT=1 (control)', omp, 'info']]) {
      const t0 = Date.now();
      const tabs = await Promise.all([0, 1].map(async () => {
        const p = await page(srv.base); await p.setInputFiles('#files', ['checkout.png', 'bank.png', 'overlap.png', 'partial.png', 'refund.png'].map(n => path.join(SHOTS, n)));
        await p.click('#extract'); await settled(p); const r = { seconds: (Date.now() - t0) / 1000, status: await text(p, '#status'), rows: await p.locator('#rows article').count() }; await p.close(); return r;
      }));
      check(id, sev, `two tabs each extracting 5 screenshots at once, ${label}`, 'both tabs: 5 read, 7 rows, < 10 s', tabs, sev === 'info' ? null : tabs.every(t => t.rows === 7 && t.seconds < 10));
    }
  } finally {
    await browser.close(); for (const s of [def, omp, bad]) s.proc.kill();
    fs.mkdirSync(path.join(HERE, 'results'), { recursive: true });
    const counts = Object.fromEntries(['PASS', 'FAIL', 'INFO'].map(s => [s, checks.filter(c => c.status === s).length]));
    fs.writeFileSync(path.join(HERE, 'results', 'browser.json'), JSON.stringify({ environment: { node: process.version, platform: `${os.platform()} ${os.release()}`, cpus: os.cpus().length, chromium: chromiumVersion, generated: new Date().toISOString().slice(0, 10) }, counts, checks }, null, 1));
    console.log('\nbrowser:', counts);
  }
})();
