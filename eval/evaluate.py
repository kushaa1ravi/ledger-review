"""Sends only images and OCR text to the same routes used by the app; key opens after predictions."""
import json, sys, time, statistics, urllib.request
from pathlib import Path
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE.parent))
from ledger import batch
BASE='http://127.0.0.1:8765'
ORDER=['checkout','bank','overlap','partial','schedule','refund','pending','split','multivalue','dark']
def request(path,body,ctype):
    req=urllib.request.Request(BASE+path,data=body,headers={'Content-Type':ctype})
    with urllib.request.urlopen(req,timeout=45) as r:return json.load(r)
def assess(rows,key):
    counts={'missed_or_extra_rows':0,'wrong_amount':0,'wrong_type':0,'fabricated_or_wrong_date':0,'missing_visible_date':0,'unblocked_duplicate':0,'false_duplicate':0,'unsafe_posted':0,'exact_candidate_rows':0,'invalid_posted_total':0}
    discrepancies=[]
    actual_posted=0; expected_posted=0
    for name,truth in key.items():
        ws=[r for r in rows if r['source'].startswith(name+' L')]
        counts['missed_or_extra_rows']+=abs(len(ws)-len(truth))
        for r,t in zip(ws,truth):
            amount, kind, date, duplicate=t; got=(r['value'],r['kind'],r['date'] or None,r['state']=='duplicate')
            if got==(amount,kind,date,duplicate): counts['exact_candidate_rows']+=1
            else: discrepancies.append({'document':name,'expected':t,'actual':got})
            counts['wrong_amount']+=r['value']!=amount
            counts['wrong_type']+=r['kind']!=kind
            counts['fabricated_or_wrong_date']+=bool(r['date'] and r['date']!=date)
            counts['missing_visible_date']+=bool(date and not r['date'])
            counts['unblocked_duplicate']+=duplicate and r['state']!='duplicate' and r['kind'].startswith('posted_')
            counts['false_duplicate']+=not duplicate and r['state']=='duplicate'
            counts['unsafe_posted']+=r['kind'].startswith('posted_') and not kind.startswith('posted_')
        direction=lambda k: 1 if k=='posted_debit' else -1 if k=='posted_credit' else 0
        actual_posted+=sum(direction(r['kind'])*round(float(r['value'])*100) for r in ws if r['state']!='duplicate')
        expected_posted+=sum(direction(k)*round(float(a)*100) for a,k,d,x in truth if not x)
    counts['invalid_posted_total']=actual_posted!=expected_posted
    return dict(metrics=counts, discrepancies=discrepancies,candidate_net_posted_inr=actual_posted/100,expected_net_posted_inr=expected_posted/100)
def main():
    docs=[]; times=[]
    for k in ORDER:
        p=HERE/'screenshots'/(k+'.png'); start=time.perf_counter()
        read=request('/ocr',p.read_bytes(),'application/octet-stream')
        times.append(time.perf_counter()-start)
        docs.append(dict(name=p.name,text=read['text']))
    start=time.perf_counter()
    after=request('/extract',json.dumps(docs).encode(),'application/json')['rows']
    parse=time.perf_counter()-start
    before=batch(docs,legacy=True)['rows']
    key=json.loads((HERE/'answer-key.json').read_text())
    report={'data':'Synthetic only. Key read after both systems output predictions. No human timing measured.',
     'screenshots':len(docs),'expected_candidates':sum(map(len,key.values())),'ocr_wall_seconds_total':round(sum(times),3),'ocr_wall_seconds_median':round(statistics.median(times),3),'parse_wall_seconds':round(parse,3),
     'heuristic_baseline':assess(before,key),'review_first_v2':assess(after,key)}
    (HERE/'results.json').write_text(json.dumps(report,indent=2),encoding='utf8'); print(json.dumps(report,indent=2))
if __name__=='__main__': main()
