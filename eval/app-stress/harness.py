"""Shared helpers for the app stress harness: launch app.py instances, raw HTTP, process stats, check records."""
import contextlib, json, os, platform, socket, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RESULTS = HERE / 'results'

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

@contextlib.contextmanager
def server(env=None, log=None):
    """Run app.py on a free port. env values of None remove that variable. Yields (base_url, Popen)."""
    port = free_port(); e = dict(os.environ)
    for k, v in (env or {}).items():
        if v is None: e.pop(k, None)
        else: e[k] = v
    out = open(log, 'w') if log else subprocess.DEVNULL
    p = subprocess.Popen([sys.executable, str(ROOT / 'app.py'), '--port', str(port)], cwd=ROOT, env=e, stdout=out, stderr=subprocess.STDOUT)
    try:
        for _ in range(150):
            try: socket.create_connection(('127.0.0.1', port), timeout=.5).close(); break
            except OSError: time.sleep(.1)
        else: raise RuntimeError('app.py did not start')
        yield f'http://127.0.0.1:{port}', p
    finally:
        p.terminate()
        try: p.wait(10)
        except subprocess.TimeoutExpired: p.kill()
        if log: out.close()

def raw(base, req: bytes, timeout=90):
    """Send raw bytes; return dict(status=..., error=..., body=...) or status 'NO RESPONSE' if the server drops the connection."""
    port = int(base.rsplit(':', 1)[1]); t0 = time.perf_counter()
    s = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    try:
        try: s.sendall(req)
        except OSError: pass  # server may answer early (e.g. 413) and close; still read what it sent
        buf = b''
        try:
            while (c := s.recv(65536)): buf += c
        except socket.timeout: return dict(status='TIMEOUT', secs=round(time.perf_counter() - t0, 2))
        except OSError:
            if not buf: return dict(status='NO RESPONSE', secs=round(time.perf_counter() - t0, 2))
    finally: s.close()
    if not buf: return dict(status='NO RESPONSE', secs=round(time.perf_counter() - t0, 2))
    head, _, body = buf.partition(b'\r\n\r\n')
    code = head.split(b'\r\n')[0].split(b' ')[1].decode()
    try: msg = json.loads(body); msg = msg.get('error') if isinstance(msg, dict) and 'error' in msg else msg
    except ValueError: msg = body[:100].decode('utf8', 'replace')
    return dict(status=int(code) if code.isdigit() else code, body=msg, bytes=len(body), secs=round(time.perf_counter() - t0, 2))

def post(base, path, body: bytes, ctype='application/octet-stream', clen=None, timeout=90):
    host = base.split('//')[1]; clen = len(body) if clen is None else clen
    h = f'POST {path} HTTP/1.1\r\nHost: {host}\r\nContent-Type: {ctype}\r\n' + ('' if clen == 'omit' else f'Content-Length: {clen}\r\n') + 'Connection: close\r\n\r\n'
    return raw(base, h.encode() + body, timeout)

def get(base, path='/', host=None, extra=''):
    return raw(base, f'GET {path} HTTP/1.1\r\nHost: {host or base.split("//")[1]}\r\n{extra}Connection: close\r\n\r\n'.encode())

def proc_stats(pid):
    """Linux only (/proc); returns None elsewhere."""
    try: st = Path(f'/proc/{pid}/status').read_text().splitlines()
    except OSError: return None
    g = lambda k: int([l for l in st if l.startswith(k)][0].split()[1])
    return dict(threads=g('Threads:'), fds=len(os.listdir(f'/proc/{pid}/fd')), rss_mb=g('VmRSS:') // 1024, peak_rss_mb=g('VmHWM:') // 1024)

def tesseract_children():
    if platform.system() != 'Linux': return None
    return len(subprocess.run(['pgrep', '-x', 'tesseract'], capture_output=True, text=True).stdout.split())

class Checks:
    """PASS/FAIL records. A FAIL is a defect found under stress; INFO is a measurement with no pass bar.
    severity = impact when the check fails (high: wrong ledger data or app unusable; medium: lost work or misleading failure; low: edge case)."""
    def __init__(self, name): self.name = name; self.items = []
    def add(self, cid, severity, check, expected, observed, ok):
        status = 'INFO' if ok is None else 'PASS' if ok else 'FAIL'
        self.items.append(dict(id=cid, status=status, severity=severity, check=check, expected=expected, observed=observed))
        print(f'{status:4} [{severity:6}] {cid:4} {check} -> {json.dumps(observed, ensure_ascii=False)[:160]}', flush=True)
    def save(self, extra=None):
        RESULTS.mkdir(exist_ok=True)
        meta = dict(python=platform.python_version(), platform=platform.platform(), cpus=os.cpu_count(), generated=time.strftime('%Y-%m-%d'))
        try: meta['tesseract'] = subprocess.run([os.environ.get('TESSERACT_CMD') or 'tesseract', '--version'], capture_output=True, text=True).stdout.split('\n')[0]
        except OSError: pass
        counts = {s: sum(i['status'] == s for i in self.items) for s in ('PASS', 'FAIL', 'INFO')}
        (RESULTS / f'{self.name}.json').write_text(json.dumps(dict(environment=meta, counts=counts, checks=self.items, **(extra or {})), indent=1, ensure_ascii=False), encoding='utf-8')
        print(f'\n{self.name}: {counts} -> {RESULTS / (self.name + ".json")}')
