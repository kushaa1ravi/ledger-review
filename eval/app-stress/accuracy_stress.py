"""Accuracy stress: rule-level edge cases, then fictional screenshots through the real /ocr and /extract routes.
A SILENT-WRONG outcome is a confident candidate row whose amount or posting status is wrong; a miss is safer
(the reviewer adds the row manually). Starts its own app.py on a free port.
Usage: python eval/app-stress/accuracy_stress.py"""
import itertools, json, sys, time, urllib.request, urllib.error
from collections import Counter, defaultdict
from harness import ROOT, Checks, server
import fixtures
sys.path.insert(0, str(ROOT))
from ledger import batch

C = Checks('accuracy')
H = 'BANK STATEMENT\nMerchant: DemoKart\nTransaction ID: TX-1\nPayment date: 2026-11-28\n'
RULE_CASES = [  # (id, severity, description, last line, expected value or None for "must not produce a value", expected kind or '*' = any non-posted)
 ('R1', 'high', 'period right after a grouped amount', 'Posted debit INR 1,540.00.', '1540.00', 'posted_debit'),
 ('R2', 'high', 'bank-SMS sentence ending in a period', 'Your account was debited by Rs. 1,540.00.', '1540.00', '*'),
 ('R3', 'high', 'OCR read the decimal point as a comma', 'Posted debit INR 1,540,00', None, None),
 ('R4', 'high', 'OCR read 0 as the letter O', 'Posted debit INR 1,54O.00', None, None),
 ('R5', 'high', 'OCR added a stray trailing digit', 'Posted debit INR 1,540.007', None, None),
 ('R6', 'high', 'OCR turned the thousands comma into a space', 'Posted debit INR 1 540.00', None, None),
 ('R7', 'medium', 'statement "Cr" suffix marks a credit', 'Posted INR 405.00 Cr', '405.00', 'posted_credit'),
 ('R8', 'high', '"not yet posted" is not posted', 'Not yet posted INR 500.00', '500.00', '*'),
 ('R9', 'high', '"yet to be posted" is not posted', 'Purchase yet to be posted INR 500.00', '500.00', '*'),
 ('R10', 'high', 'refund initiated is not a posted credit', 'Refund initiated INR 405.00', '405.00', '*'),
 ('R11', 'high', 'payment processing is not posted', 'Payment processing INR 980.00', '980.00', '*'),
 ('R12', 'high', 'upcoming autopay is not posted', 'Upcoming payment INR 499.00 on 2026-12-05', '499.00', '*'),
 ('R13', 'high', 'future "will be debited" is not posted', 'Payment of INR 499.00 will be debited on 5 Dec 2026', '499.00', '*'),
 ('R14', 'high', 'UPI mandate "blocked" amount is not posted', 'Payment amount blocked INR 2,000.00', '2000.00', '*'),
 ('R15', 'high', 'lakh grouping', 'Posted debit ₹ 1,00,000.00', '100000.00', 'posted_debit'),
 ('R16', 'high', '"/-" suffix', 'Posted debit Rs. 1,540/-', '1540.00', 'posted_debit'),
 ('R17', 'high', 'pending authorisation stays unposted (control)', 'Pending authorisation INR 980.00', '980.00', '*'),
]
DATES = ['2026-11-28', '28 Nov 2026', '28 November 2026', '28 NOV 2026', '28/11/2026', '28-11-2026', '28.11.2026', 'Nov 28, 2026', '28th Nov 2026', '28 Sept 2026', '28-Nov-2026', '2026-11-28T10:15:00', '28 Nov 26']

def rules():
    for cid, sev, desc, line, value, kind in RULE_CASES:
        rows = batch([{'name': 'case', 'text': H + line}])['rows']; got = [(r['value'], r['kind']) for r in rows]
        if value is None: ok = not got
        else: ok = len(got) == 1 and got[0][0] == value and (not got[0][1].startswith('posted_') if kind == '*' else got[0][1] == kind)
        C.add(cid, sev, f'rule: {desc} — "{line}"', 'no row' if value is None else f'{value} as {"non-posted" if kind == "*" else kind}', got, ok)
    found = {d: batch([{'name': 'd', 'text': f'BANK STATEMENT\nPosted debit INR 10.00 on {d}'}])['rows'][0]['date'] for d in DATES}
    C.add('R18', 'info', 'date formats recognised (others stay "Unknown")', 'measurement', dict(recognised=[d for d, v in found.items() if v], unknown=[d for d, v in found.items() if not v]), None)
    stmt = 'BANK STATEMENT\nMerchant: DemoKart\nTransaction ID: AA-100\n28 Nov 2026 Posted debit INR 500.00\n28 Nov 2026 Posted debit INR 750.00\n27 Nov 2026 Posted debit INR 500.00'
    rows = batch([{'name': 'stmt', 'text': stmt}])['rows']
    C.add('R19', 'high', 'multi-transaction statement: a ₹500 debit on a different date is not blocked as a duplicate', 'no duplicate state', [(r['value'], r['date'], r['ref'], r['state']) for r in rows], not any(r['state'] == 'duplicate' for r in rows))

def call(base, path, body, ctype):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=body, headers={'Content-Type': ctype}), timeout=120) as r: return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, json.load(e)

def ocr_extract(base, image_bytes, name='x.png'):
    code, o = call(base, '/ocr', image_bytes, 'application/octet-stream')
    text = o.get('text', '') if code == 200 else ''
    code2, e = call(base, '/extract', json.dumps([{'name': name, 'text': text}]).encode(), 'application/json') if text.strip() else (200, {'rows': []})
    return text, e.get('rows', []) if code2 == 200 else e

def ocr_matrix(base):
    fonts = fixtures.fonts()
    amounts = ['1,317.55', '2,450.00', '12,999.00', '1,00,000.00', '499.00', '71.09', '8,640.50', '3,005.50']
    prefixes = {'INR': 'INR ', 'Rs.': 'Rs. ', '₹': '₹'}
    templates = {'label line': 'Posted debit {p}{a}', 'sentence ending in "."': 'Your account was debited by {p}{a}.'}
    sizes = {'28px': 28, '18px': 18}; degrade = {'clean PNG': fixtures.png, 'phone JPEG 0.7x q55': fixtures.phone_jpeg}
    out = []; t0 = time.time()
    for (fam, path), pre, tpl, size, deg, amt in itertools.product(fonts.items(), prefixes, templates, sizes, degrade, amounts):
        if pre == '₹' and not fixtures.has_glyph(path, '₹'): continue
        line = templates[tpl].format(p=prefixes[pre], a=amt)
        img = fixtures.render(['BANK STATEMENT', 'Merchant: DemoKart', 'Transaction ID: TX-1', line], font=path, size=sizes[size])
        text, rows = ocr_extract(base, degrade[deg](img))
        want = f'{float(amt.replace(",", "")):.2f}'; vals = [r['value'] for r in rows]
        outcome = 'correct' if vals == [want] else 'missed' if not vals else 'silent-wrong' if want not in vals else 'extra rows'
        out.append(dict(font=fam, prefix=pre, template=tpl, size=size, degrade=deg, amount=amt, outcome=outcome, values=vals,
                        kinds=[r['kind'] for r in rows], ocr_line=(text.strip().splitlines() or [''])[-1]))
    agg = lambda key, flt=lambda r: True: {k: dict(Counter(r['outcome'] for r in out if r[key] == k and flt(r))) for k in dict.fromkeys(r[key] for r in out)}
    summary = dict(screenshots=len(out), seconds=round(time.time() - t0), fonts=list(fonts), by_prefix=agg('prefix'), by_template_non_rupee=agg('template', lambda r: r['prefix'] != '₹'),
                   by_font=agg('font'), by_degrade=agg('degrade'))
    rupee = [r for r in out if r['prefix'] == '₹']
    C.add('O1', 'high', 'OCR: amounts written with the ₹ symbol are captured', 'most correct', dict(rupee=dict(Counter(r['outcome'] for r in rupee)),
          ocr_reads_rupee_as=Counter(r['ocr_line'].replace('Posted debit', '').strip()[:3] for r in rupee if r['template'] == 'label line').most_common(6)),
          sum(r['outcome'] == 'correct' for r in rupee) > len(rupee) / 2)
    sent = [r for r in out if r['template'] != 'label line' and r['prefix'] != '₹' and ',' in r['amount']]
    bad = [r for r in sent if r['outcome'] == 'silent-wrong']
    C.add('O2', 'high', 'OCR: grouped amounts in sentences ending with "." are not silently truncated', '0 silent-wrong', dict(silent_wrong=f'{len(bad)}/{len(sent)}', examples=[f'{r["amount"]} -> {r["values"]}' for r in bad[:4]]), not bad)
    lab = [r for r in out if r['template'] == 'label line' and r['prefix'] != '₹']
    lab_bad = [r for r in lab if r['outcome'] == 'silent-wrong']
    C.add('O3', 'high', 'OCR: "Posted debit INR/Rs. amount" lines never produce a wrong amount', '0 silent-wrong', dict(correct=f'{sum(r["outcome"] == "correct" for r in lab)}/{len(lab)}', missed=sum(r['outcome'] == 'missed' for r in lab),
          silent_wrong=[dict(amount=r['amount'], ocr=r['ocr_line'], values=r['values'], kinds=r['kinds'], font=r['font'], size=r['size'], degrade=r['degrade']) for r in lab_bad]), not lab_bad)
    return summary, [r for r in out if r['outcome'] == 'silent-wrong']

def layouts(base):
    text, rows = ocr_extract(base, fixtures.png(fixtures.upi_success()), 'upi-success.png')
    C.add('O4', 'high', 'typical UPI "Payment successful" screen yields a candidate row', '1 row for ₹1,317.55', dict(rows=[(r['value'], r['kind']) for r in rows] if isinstance(rows, list) else rows, ocr_amount_line=([l for l in text.splitlines() if l.strip()] + ['', ''])[1]), bool(rows) and isinstance(rows, list))
    img, header, tx = fixtures.statement(30)
    text, rows = ocr_extract(base, fixtures.png(img), 'phone-statement.png')
    dup = sum(r['state'] == 'duplicate' for r in rows); refs = sorted({r['ref'] for r in rows})
    C.add('O5', 'high', 'phone-size statement with 30 distinct debits: none blocked as duplicates', '0 blocked', dict(rows=len(rows), blocked_as_duplicate=dup, refs_used=refs), dup == 0)
    img, tx = fixtures.tall_statement(); t = time.time()
    code, o = call(base, '/ocr', fixtures.png(img), 'application/octet-stream'); ocr_s = round(time.time() - t, 1)
    text = o.get('text', '')
    code2, e = call(base, '/extract', json.dumps([{'name': 'bank.png', 'text': 'BANK STATEMENT\nTransaction ID: B-1\nPosted debit INR 5.00'}, {'name': 'tall-statement.png', 'text': text}]).encode(), 'application/json')
    C.add('O6', 'medium', 'batch with a 19.7 MP scrolling statement (under the 20 MP limit) still returns rows', '200 with rows', dict(megapixels=round(img.width * img.height / 1e6, 1), ocr_status=code, ocr_seconds=ocr_s, ocr_chars=len(text), extract_status=code2, message=e.get('error')), code2 == 200)

if __name__ == '__main__':
    rules()
    with server() as (base, _):
        summary, wrong = ocr_matrix(base)
        layouts(base)
    C.save(dict(ocr_matrix=summary, ocr_silent_wrong_examples=wrong[:12]))
