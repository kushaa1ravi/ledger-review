"""Conservative screenshot extraction. Tesseract does the OCR; rules classify evidence."""
import datetime as dt
import io, os, re, shutil, subprocess
from decimal import Decimal
from pathlib import Path
from PIL import Image, ImageOps
Image.MAX_IMAGE_PIXELS = 20_000_000
RE_AMOUNT = re.compile(r'(?i)(?<!\w)(?:INR\s*|Rs\.?\s*|₹\s*)([0-9][0-9,]*(?:\.\d{1,2})?)(?![\d.])')
# Only a clearly labeled, line-final decimal may be recovered without a marker.
# Never infer a currency from this match or consider it exportable without review.
RE_BARE_POSTED = re.compile(
    r'^posted\s+(?:card\s+)?(?:debit|credit|refund)\s*:?\s*'
    r'((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})*,[0-9]{3})\.[0-9]{2})$',
    re.I,
)
RE_DATE = re.compile(r'(?i)\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b')
FIELDS = {'merchant':r'(?:marketplace|merchant|retailer|store)', 'seller':r'seller', 'order_id':r'order\s*(?:ID|no\.?|number|#)', 'invoice_id':r'invoice\s*(?:ID|no\.?|number|#)', 'transaction_id':r'(?:transaction|txn|reference)\s*(?:ID|no\.?|number|#)', 'order_date':r'order\s*date', 'payment_date':r'(?:payment|posted|transaction)\s*date', 'delivery_date':r'delivery\s*date', 'payment_method':r'(?:paid with|payment method|payment mode|payment instrument)', 'product':r'(?:item|product)', 'quantity':r'(?:qty|quantity)', 'status':r'(?:order status|payment status|delivery status|status)', 'category':r'category', 'fulfillment':r'(?:return policy|delivery method|invoice availability)', 'offer':r'(?:promotion|discount code|validity|offer)'}

def date_in(line):
    m = RE_DATE.search(line)
    if not m: return ''
    s=m.group()
    for fmt in ('%Y-%m-%d','%d %b %Y','%d %B %Y'):
        try: return dt.datetime.strptime(s,fmt).date().isoformat()
        except ValueError: pass
    return ''

def ocr(data):
    binary=os.environ.get('TESSERACT_CMD') or shutil.which('tesseract')
    if not binary and os.name=='nt':
        path=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'Tesseract-OCR'/'tesseract.exe'
        if path.is_file(): binary=str(path)
    if not binary: raise RuntimeError('Tesseract not found. See README for setup.')
    with Image.open(io.BytesIO(data)) as image:
        if image.format not in ('PNG','JPEG','WEBP','BMP','GIF','TIFF'):
            raise ValueError('Unsupported image format.')
        image=ImageOps.autocontrast(ImageOps.grayscale(ImageOps.exif_transpose(image)))
        if image.width<1000 and image.width*image.height*4 <= 20_000_000:
            image=image.resize((image.width*2,image.height*2),Image.Resampling.LANCZOS)
        out=io.BytesIO()
        image.save(out,'PNG')
    p=subprocess.run([binary,'stdin','stdout','-l','eng','--psm','6'],input=out.getvalue(),capture_output=True,timeout=40)
    if p.returncode: raise RuntimeError('OCR failed. Check Tesseract and its English language pack.')
    return p.stdout.decode('utf-8','replace')

def extract(doc, legacy=False):
    lines=[(i+1,x.strip()) for i,x in enumerate(doc['text'].splitlines()) if x.strip()]
    fields={}; field_sources={}
    for i,line in lines:
        for key,pat in FIELDS.items():
            if key in fields: continue
            m=re.match(r'^'+pat+r'\s*[:#]\s*(.+)$',line,re.I)
            if m:
                v=m.group(1).strip()
                if key.endswith('_date'):
                    field_sources[key]=f'L{i}: {line}'
                    v=date_in(v)
                    if not v: continue
                fields[key]=v
                field_sources[key]=f'L{i}: {line}'
    whole=' '.join(t.lower() for _,t in lines)
    posted_doc=bool(re.search(r'\b(bank statement|card statement|posted transactions?)\b',whole))
    planned_doc=bool(re.search(r'\b(checkout|order summary|emi schedule|emi illustration|quote|estimated)\b',whole))
    rows=[]
    for i,line in lines:
        matches=list(RE_AMOUNT.finditer(line))
        currency_evidence = 'visible'
        if not matches and not legacy:
            bare = RE_BARE_POSTED.fullmatch(line)
            if bare:
                matches = [bare]
                currency_evidence = 'needs_confirmation'
        if not matches: continue
        low=line.lower()
        for j,m in enumerate(matches):
            amount=Decimal(m.group(1).replace(',',''))
            # A second currency value on one line is never silently consolidated.
            label=line[:m.start(1) if currency_evidence == 'needs_confirmation' else m.start()].strip(' :|–-')
            if not label: label=line[m.end():].strip(' :|–-') or 'Unlabelled amount'
            line_posted=bool(re.search(r'\bposted\b',low))
            credit=bool(re.search(r'\b(refund|credited|credit received|posted (?:card )?credit|reversal)\b',low))
            component=bool(re.search(r'\b(subtotal|shipping|discount|delivery fee|tax|gst|interest|processing fee|mrp|list price|offer fee|platform fee|unit price)\b',label.lower()))
            explicit_nonposted=bool(re.search(r'\b(pending|estimated|estimate|scheduled|projected|illustrative|due|authori[sz]ation|hold|not posted|unposted|failed|cancelled)\b',low))
            settlement=bool(re.search(r'\b(transaction|purchase|payment|paid|debit|credit|refund|charge)\b',low))
            if legacy:
                kind='posted_debit' if re.search(r'\b(total|charge|debit|paid)\b',low) else 'unclassified'
                date=date_in(line) or next((d for _,l in lines if (d:=date_in(l))), '')
            else:
                if explicit_nonposted: kind='estimate' if planned_doc or re.search(r'\b(estimate[d]?|scheduled|projected|illustrative)\b',low) else 'unclassified'
                elif (line_posted or (posted_doc and not planned_doc and settlement)) and not re.search(r'\b(total|balance|limit)\b',low): kind='posted_credit' if credit else 'posted_debit'
                elif component: kind='component'
                elif planned_doc: kind='estimate'
                else: kind='unclassified'
                date=date_in(line)
                if not date and kind.startswith('posted_'): date=fields.get('payment_date','')
            code=fields.get('transaction_id','') if kind.startswith('posted_') else fields.get('order_id','')
            source=f"{doc['name']} L{i}: {line}"
            if date and date != date_in(line) and not legacy:
                source+=f" | payment date: {field_sources.get('payment_date','')}"
            warnings=[]
            if currency_evidence == 'needs_confirmation':
                warnings.append('Amount recovered from the posted line; INR is not visible')
            if len(matches)>1: warnings.append('Multiple amounts on one line')
            if not date: warnings.append('Date unknown')
            if not code: warnings.append('Reference unknown')
            if kind=='unclassified': warnings.append('Posting status not established')
            rows.append(dict(source=source, source_line=i, source_text=line, label=label, currency='INR' if currency_evidence == 'visible' else '', currency_evidence=currency_evidence, value=f'{abs(amount):.2f}', kind=kind,
                date=date, ref=code, provenance='visible', warning='; '.join(warnings), state='pending',
                merchant=fields.get('merchant',''), order_id=fields.get('order_id','')))
    return {'fields':fields,'field_sources':field_sources,'rows':rows}

def batch(docs,legacy=False):
    details=[extract(d,legacy=legacy) for d in docs]
    rows=[r for d in details for r in d['rows']]
    for i, detail in enumerate(details):
        for r in detail['rows']:
            r['document_index'] = i
    if not legacy:
        row_indices = {id(r): i for i, r in enumerate(rows)}
        # Shared merchant/date/amount across uploads is a prompt for review,
        # not proof. In particular, identical lines can both be real in one statement.
        seen_refs, weak_groups = {}, {}
        for doc_index, detail in enumerate(details):
            for r in detail['rows']:
                if not r['kind'].startswith('posted_'):
                    continue
                value_key = (r['kind'], r['currency'], r['value'])
                ref = r['ref'].strip().casefold()
                merchant = r['merchant'].strip().casefold()
                if ref and r['currency']:
                    key = (*value_key, ref)
                    matches = seen_refs.setdefault(key, [])
                    first = next((q for q in matches
                                  if not (q['date'] and r['date'] and q['date'] != r['date'])
                                  and not (q['merchant'] and merchant and
                                           q['merchant'].strip().casefold() != merchant)), None)
                    if first is not None:
                        r['warning'] = '; '.join(filter(None, [r['warning'], 'Matching transaction reference']))
                        r['state'] = 'duplicate'
                        r['match_review'] = {'type': 'reference', 'row_index': row_indices[id(first)]}
                        first.setdefault('match_review', {'type': 'reference', 'row_index': row_indices[id(r)]})
                        if 'Repeated reference' not in first['warning']:
                            first['warning'] = '; '.join(filter(None, [first['warning'], 'Repeated reference; confirm one charge']))
                    else:
                        matches.append(r)
                elif not ref and r['currency'] and r['date'] and merchant:
                    weak_groups.setdefault((*value_key, r['date'], merchant), []).append((doc_index, r))
        for group in weak_groups.values():
            if len({doc_index for doc_index, _ in group}) < 2:
                continue
            first_doc, first = group[0]
            other = next(r for index, r in group if index != first_doc)
            for doc_index, r in group:
                r['needs_duplicate_review'] = True
                r['match_review'] = {'type': 'overlap',
                                     'row_index': row_indices[id(other if doc_index == first_doc else first)]}
                note = 'Similar payment in another screenshot; check originals before confirming'
                r['warning'] = '; '.join(filter(None, [r['warning'], note]))
    return {'rows':rows,'documents':[dict(name=d['name'],text=d['text'],**{k:v for k,v in details[i].items() if k!='rows'}) for i,d in enumerate(docs)]}
