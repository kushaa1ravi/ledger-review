"""Original stress scenarios, retained as regression tests after the v2 changes."""
import json, time
from fixtures import render,HERE
from evaluate import request,assess
inputs={
 'no-prefix.png':['DEBIT CARD','Merchant: North Shop','Payment date: 28 Nov 2026','Posted debit 820.10'],
 'tight-crop.png':['Merchant: Sun Tool','Transaction ID: SN-3541','Card payment INR 350.15'],
 'equal-no-refs.png':['BANK STATEMENT','Merchant: Birch Digital','Payment date: 28 Nov 2026','Posted debit INR 95.00','Posted debit INR 95.00'],
 'no-date.png':['BANK STATEMENT','Merchant: Paper Works','Transaction ID: PX-8285','Posted debit INR 68.00']
}
docs=[]
for name,lines in inputs.items():
    p=HERE/'screenshots'/name
    render(name,lines).save(p)
    docs.append({'name':name,'text':request('/ocr',p.read_bytes(),'application/octet-stream')['text']})
rows=request('/extract',json.dumps(docs).encode(),'application/json')['rows']
key=json.loads((HERE/'stress-key.json').read_text())
res={'screenshots':len(inputs),'expected_candidates':sum(map(len,key.values())),**assess(rows,key)}
(HERE/'stress-results.json').write_text(json.dumps(res,indent=2),encoding='utf-8')
print(json.dumps(res,indent=2))
