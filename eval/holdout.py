"""Predefined fictional cases with new wording and layouts. Run against localhost."""
import json
from fixtures import render, HERE
from evaluate import request, assess

# One screenshot can produce several distinct rows. The scorer opens the
# separate answer key only after the app has returned its predictions.
CASES = {
    'plain-credit': ['CREDIT CARD ACTIVITY', 'Merchant: Marigold Books', 'Payment date: 2026-12-02', 'Posted refund: 121.55'],
    'foreign-currency': ['CREDIT CARD ACTIVITY', 'Merchant: Maple Notebooks', 'Posted debit: USD 530.15'],
    'merchant-decimal': ['CARD STATEMENT', 'Merchant: Orchard 24.75', 'Posted debit: INR 99.50'],
    'amount-followed-by-breakdown': ['CREDIT CARD ACTIVITY', 'Posted debit 100.20 fee 2.00'],
    'pending-bare': ['CARD STATEMENT', 'Pending debit 340.00', 'Posted debit INR 30.60'],
    'same-ref-new-date-a': ['CARD STATEMENT', 'Txn ID: PH-3491', 'Payment date: 2026-12-02', 'Merchant: Lilac Cinema', 'Posted debit INR 105.00'],
    'same-ref-new-date-b': ['CARD STATEMENT', 'Txn ID: PH-3491', 'Payment date: 2026-12-03', 'Merchant: Pine Cinema', 'Posted debit INR 105.00'],
    'weak-cross-doc-a': ['CARD STATEMENT', 'Merchant: Acorn Grocer', 'Payment date: 2026-12-02', 'Posted debit INR 27.55'],
    'weak-cross-doc-b': ['BANK STATEMENT', 'Merchant: Acorn Grocer', 'Payment date: 2026-12-02', 'Posted debit INR 27.55'],
    'legacy-token-in-label': ['CARD STATEMENT', 'Merchant: Cedar Arcade', 'Posted debit 82.35 points'],
}

def make_screenshots():
    out = HERE / 'holdout-screenshots'
    out.mkdir(exist_ok=True)
    paths = []
    for name, lines in CASES.items():
        p = out / (name + '.png')
        im = render(name, lines)
        if name.endswith('-b'):
            im = im.crop((18, 14, im.width - 20, im.height - 22))
        im.save(p)
        paths.append(p)
    return paths

def main():
    docs = [{'name': p.name, 'text': request('/ocr', p.read_bytes(), 'application/octet-stream')['text']}
            for p in make_screenshots()]
    rows = request('/extract', json.dumps(docs).encode(), 'application/json')['rows']
    key = json.loads((HERE / 'holdout-key.json').read_text())
    verification = [(r['source'].split(' L')[0], r.get('currency_evidence') == 'needs_confirmation', bool(r.get('needs_duplicate_review'))) for r in rows]
    cautions = {
        'currency_requires_confirmation': sorted(n for n, c, _ in verification if c),
        'cross_screenshot_pair_flagged': sorted(n for n, _, d in verification if d),
    }
    result = {'screenshots': len(docs), 'expected_candidates': sum(map(len,key.values())),
              **assess(rows, key), 'extra_checks': cautions}
    (HERE / 'holdout-results.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(result, indent=2))
    return not (
        result['metrics']['exact_candidate_rows'] == result['expected_candidates']
        and not result['metrics']['missed_or_extra_rows']
        and cautions == {'currency_requires_confirmation': ['plain-credit.png'],
                         'cross_screenshot_pair_flagged': ['weak-cross-doc-a.png', 'weak-cross-doc-b.png']}
    )

if __name__ == '__main__':
    raise SystemExit(main())
