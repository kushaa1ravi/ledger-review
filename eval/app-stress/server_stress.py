"""Server stress: malformed input, Tesseract misconfiguration, concurrency, amplification, soak.
Starts its own app.py instances on free ports; does not need (or touch) a running server.
Usage: python eval/app-stress/server_stress.py [--quick]   (--quick skips the slow default-config OCR concurrency phases)"""
import io, json, os, platform, socket, statistics, struct, sys, tempfile, threading, time, zlib
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from harness import ROOT, Checks, server, raw, post, get, proc_stats, tesseract_children
import fixtures

QUICK = '--quick' in sys.argv
SHOTS = ROOT / 'eval' / 'screenshots'
BENCH = [(SHOTS / f'{n}.png').read_bytes() for n in ['checkout', 'bank', 'overlap', 'partial', 'schedule', 'refund', 'pending', 'split', 'multivalue', 'dark']]
C = Checks('server')
GOOD_MSG = 'Check that Tesseract'

def http(base, path, body, ctype, timeout=120):
    t = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=body, headers={'Content-Type': ctype}), timeout=timeout) as r: code, data = r.status, r.read()
    except urllib.error.HTTPError as e: code, data = e.code, e.read()
    except Exception as e: code, data = type(e).__name__, b''
    return code, time.perf_counter() - t, data

def phase(base, path, bodies, ctype, conc):
    t0 = time.perf_counter()
    with ThreadPoolExecutor(conc) as ex: res = list(ex.map(lambda b: http(base, path, b, ctype), bodies))
    wall = time.perf_counter() - t0; lat = sorted(r[1] for r in res); codes = {}
    for r in res: codes[str(r[0])] = codes.get(str(r[0]), 0) + 1
    return dict(concurrency=conc, requests=len(bodies), codes=codes, requests_per_s=round(len(bodies) / wall, 1),
                p50_s=round(statistics.median(lat), 3), p95_s=round(lat[int(.95 * (len(lat) - 1))], 3), max_s=round(lat[-1], 3))

def corrupt_idat(data):
    i = data.index(b'IDAT'); n = struct.unpack('>I', data[i - 4:i])[0]; p = bytearray(data[i + 4:i + 4 + n])
    for k in range(20, min(len(p), 400), 7): p[k] ^= 0xFF
    return data[:i + 4] + bytes(p) + struct.pack('>I', zlib.crc32(b'IDAT' + p) & 0xffffffff) + data[i + 8 + n:]

def peak_rss_during(pid, fn):
    box = dict(peak=0, stop=False)
    def watch():
        while not box['stop']:
            s = proc_stats(pid)
            if s: box['peak'] = max(box['peak'], s['rss_mb'])
            time.sleep(.02)
    th = threading.Thread(target=watch, daemon=True); th.start()
    try: return fn(), (box['peak'] or None)
    finally: box['stop'] = True; th.join()

def robustness(base):
    bank = BENCH[1]; jpg = io.BytesIO(); Image.open(io.BytesIO(bank)).convert('RGB').save(jpg, 'JPEG', quality=90); jpg = jpg.getvalue()
    responded = lambda r: isinstance(r['status'], int)
    for cid, label, body in [('H1', 'truncated PNG (first half, e.g. partially synced file)', bank[:len(bank) // 2]),
                             ('H2', 'PNG cut after 100 bytes', bank[:100]),
                             ('H3', 'PNG with corrupt image data (valid CRC)', corrupt_idat(bank)),
                             ('H4', 'truncated JPEG (60%)', jpg[:int(len(jpg) * .6)])]:
        r = post(base, '/ocr', body)
        C.add(cid, 'medium', f'/ocr {label}: client gets an HTTP error response', '4xx JSON error (or 200 with partial text)', r, responded(r))
    r = post(base, '/ocr', fixtures.png(Image.new('L', (6000, 5000), 255)))
    C.add('H5', 'low', '/ocr 30 MP image is rejected (UI and README promise "under 20 megapixels")', 400, r, r['status'] == 400)
    r = post(base, '/ocr', fixtures.png(Image.new('L', (8200, 5000), 255)))
    C.add('H6', 'low', '/ocr 41 MP image is rejected', 400, r, r['status'] == 400)
    img = fixtures.render(['Posted debit INR 1,317.55'], mode='RGBA', bg=(0, 0, 0, 0), fg=(0, 0, 0, 255))
    r = post(base, '/ocr', fixtures.png(img))
    C.add('H7', 'low', '/ocr PNG with transparent background and dark text is read', 'text containing 1,317.55', r, '1,317.55' in str(r.get('body')))
    r = post(base, '/ocr', b'')
    C.add('H8', 'low', '/ocr 0-byte file gets an accurate message', 'not "under 10 MB"', r, '10 MB' not in str(r.get('body')))
    r = post(base, '/extract', b'[' * 100000 + b']' * 100000, 'application/json')
    C.add('H9', 'low', '/extract deeply nested JSON returns 400, not an OCR outage message', 400, r, r['status'] == 400)
    r = post(base, '/extract', b'[{"name":"a.png","text":"Posted debit INR 5.00"}]', 'application/json; charset=utf-8')
    C.add('H10', 'low', '/extract with "application/json; charset=utf-8" is not a 404', '200 or 415', r, r['status'] in (200, 415))
    r = post(base, '/extract', json.dumps([{'name': 'a.png', 'text': 'Posted debit INR 5.00'}, {'name': 'long.png', 'text': 'x' * 20001}]).encode(), 'application/json')
    C.add('H11', 'medium', '/extract: one OCR text over 20,000 chars does not sink the whole batch', 'rows for a.png, or a message naming long.png', r, r['status'] == 200 or 'long.png' in str(r.get('body')))
    r = post(base, '/extract', b'[{"name":"shot\\ud800.png","text":"Posted debit INR 5.00"}]', 'application/json')
    C.add('H12', 'low', '/extract tolerates an unpaired surrogate in a file name (possible on Windows)', 200, r, r['status'] == 200)
    r1, r2 = get(base, host=f'evil.example:{base.rsplit(":", 1)[1]}'), get(base, extra='Origin: https://evil.example\r\n')
    C.add('H13', 'high', 'DNS-rebinding Host and cross-site Origin are refused', '403, 403', [r1['status'], r2['status']], r1['status'] == r2['status'] == 403)
    r = post(base, '/ocr', b'\0' * (10 * 1024 * 1024 + 1))
    C.add('H14', 'low', '/ocr over 10 MB returns 413 even though the body is not read', 413, r, r['status'] == 413)

def misconfiguration():
    tmp = tempfile.mkdtemp(prefix='ledger-stress-')
    cases = [('M1', 'medium', 'TESSERACT_CMD points to a missing file (typo in README step 4)', {'TESSERACT_CMD': os.path.join(tmp, 'Tesseract-OCR', 'tesseract.exe')}),
             ('M2', 'medium', 'TESSERACT_CMD points to the install folder, not the .exe', {'TESSERACT_CMD': tmp}),
             ('M3', 'medium', 'Tesseract present but English data missing', {'TESSDATA_PREFIX': tmp})]
    if os.name != 'nt': cases.append(('M4', 'medium', 'Tesseract not installed / not on PATH', {'TESSERACT_CMD': None, 'PATH': os.path.join(tmp, 'nothing')}))
    for cid, sev, label, env in cases:
        with server(env) as (base, _):
            r = post(base, '/ocr', BENCH[1])
        C.add(cid, sev, f'{label}: user gets the setup help message', f'503 "{GOOD_MSG}..."', r, r['status'] == 503 and GOOD_MSG in str(r.get('body')))

def load(base, pid, base_omp):
    # The real OCR transcripts of the 10 benchmark screenshots, as the UI would send them.
    docs = [dict(name=f'{i}.png', text=json.loads(http(base, '/ocr', b, 'application/octet-stream')[2])['text']) for i, b in enumerate(BENCH)]
    body = json.dumps(docs).encode()
    p = phase(base, '/extract', [body] * 200, 'application/json', 1)
    C.add('L1', 'info', '/extract throughput, 10 documents per request, sequential', 'measurement', p, None)
    p = phase(base, '/extract', [body] * 300, 'application/json', 64)
    C.add('L2', 'low', '/extract burst of 64 concurrent clients all get responses', 'all 200', p, set(p['codes']) == {'200'})
    plan = [(1, 8)] + ([] if QUICK else [(2, 6), (4, 8)])
    for label, b, sev in [('default environment', base, 'high'), ('OMP_THREAD_LIMIT=1 (control)', base_omp, 'info')]:
        for conc, n in plan if b is base else [(1, 8), (2, 6), (4, 8)]:
            p = phase(b, '/ocr', [BENCH[i % len(BENCH)] for i in range(n)], 'application/octet-stream', conc)
            ok = None if sev == 'info' else (set(p['codes']) == {'200'} and p['p95_s'] < 10)
            C.add(f'L3.{conc}' if b is base else f'L4.{conc}', sev if b is base else 'info', f'/ocr {conc} concurrent requests, {label}', 'all 200, p95 < 10 s', p, ok)
    t = tesseract_children()
    C.add('L5', 'medium', 'no Tesseract processes left behind after timeouts', 0, t, None if t is None else t == 0)
    # Stalled clients: announce a body, send 10 bytes, go quiet.
    host = base.split('//')[1]; held = []
    for _ in range(200):
        s = socket.create_connection(('127.0.0.1', int(base.rsplit(':', 1)[1])))
        s.sendall(f'POST /ocr HTTP/1.1\r\nHost: {host}\r\nContent-Type: application/octet-stream\r\nContent-Length: 100000\r\n\r\n0123456789'.encode()); held.append(s)
    time.sleep(10)
    alive = 0
    for s in held:
        s.setblocking(False)
        try: alive += s.recv(1) != b''
        except BlockingIOError: alive += 1
        except OSError: pass
    during = proc_stats(pid)
    for s in held: s.close()
    time.sleep(1)
    C.add('L6', 'low', '200 stalled uploads are timed out by the server within 10 s', 'connections closed by server', dict(still_open=alive, server_during=during), alive == 0)
    # Amplification: one document within the validator's caps (20,000 chars) but on a single line.
    one_line = [{'name': 'one-line.png', 'text': 'Rs1 ' * 5000}]
    (code, secs, data), peak = peak_rss_during(pid, lambda: http(base, '/extract', json.dumps(one_line).encode(), 'application/json', 300))
    obs = dict(status=code, request_kb=round(len(json.dumps(one_line)) / 1e3, 1), response_mb=round(len(data) / 1e6, 1), seconds=round(secs, 1), server_peak_rss_mb=peak)
    C.add('L7', 'medium', '/extract work is bounded for a 20,000-char single-line document', 'response < 10 MB and < 3 s', obs, len(data) < 10e6 and secs < 3)
    # Soak: memory and handles return to a plateau.
    time.sleep(2); before = proc_stats(pid)  # let handler threads from earlier phases exit
    for i in range(150):
        http(base, '/ocr', BENCH[i % len(BENCH)], 'application/octet-stream'); http(base, '/extract', body, 'application/json')
    time.sleep(1); after = proc_stats(pid)
    C.add('L8', 'medium', '150 sequential OCR + extract calls: no thread/FD growth', 'threads and fds not above the starting values', dict(before=before, after=after),
          None if not before else (after['threads'] <= before['threads'] and after['fds'] <= before['fds']))

if __name__ == '__main__':
    with server() as (base, p), server({'OMP_THREAD_LIMIT': '1'}) as (base_omp, _):
        robustness(base)
        misconfiguration()
        load(base, p.pid, base_omp)
    C.save(dict(note='Synthetic inputs only. OCR concurrency results depend on CPU count and on whether the Tesseract build uses OpenMP.'))
