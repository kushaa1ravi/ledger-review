'use strict';
const $=id=>document.getElementById(id);
const node=(tag,t,cls)=>{const e=document.createElement(tag);if(t!==undefined)e.textContent=t;if(cls)e.className=cls;return e;};
const money=n=>'₹'+(Number(n)/100).toFixed(2);
const cents=s=>/^\d{1,12}(?:\.\d{1,2})?$/.test(String(s).trim())?Math.round(Number(s)*100):null;
const kinds={posted_debit:'Posted debit',posted_credit:'Posted refund / credit',estimate:'Checkout / EMI estimate',component:'Price / fee / discount detail',unclassified:'Posting unknown'};
let rows=[],documents=[],preview=[],capture=0,runStart=0,runMode='',clock=null;
const demo=[
 {name:'SYNTHETIC – checkout',text:'CHECKOUT SUMMARY\nMarketplace: Sample Cart\nProduct: USB-C hub\nQuantity: 1\nOrder ID: SC-1029\nOrder date: 2026-11-25\nShipping: INR 40.00\nEstimated checkout total INR 1,540.00'},
 {name:'SYNTHETIC – statement',text:'CARD STATEMENT\nMerchant: Sample Cart\nTransaction ID: TX-0722\nPayment date: 2026-11-27\nPosted debit INR 1,555.00'},
 {name:'SYNTHETIC – overlapping crop',text:'CARD STATEMENT\nMerchant: Sample Cart\nTransaction ID: TX-0722\nPosted debit INR 1,555.00'}];
async function post(url,body,type){const r=await fetch(url,{method:'POST',headers:{'Content-Type':type},body});const b=await r.json();if(!r.ok)throw Error(b.error);return b;}
function clearPreviews(){for(const u of preview)if(u)URL.revokeObjectURL(u);preview=[];}
function renderDocs(){
 $('docs').replaceChildren();documents.forEach((d,i)=>{
   const box=node('details');box.append(node('summary',d.name+' · source evidence'));if(preview[i]){const img=node('img');img.src=preview[i];img.alt=d.name;box.append(img);}
   const fields=Object.entries(d.fields||{});if(fields.length){const list=node('ul');for(const [k,v] of fields)list.append(node('li',k.replaceAll('_',' ')+': '+v+' · '+d.field_sources[k]));box.append(list);}
   box.append(node('pre',d.text||'No text detected. Try a sharper crop.'));$('docs').append(box);
 });
}
function control(label,key,row,opts,onchange){
 const lab=node('label',label),field=node(opts?'select':'input');if(opts){for(const [k,v] of Object.entries(opts)){const o=node('option',v);o.value=k;field.append(o);}}
 else if(key==='date')field.type='date'; else if(key==='value')field.inputMode='decimal';
 field.value=row[key]||'';field.addEventListener('change',()=>onchange(field.value));lab.append(field);return lab;
}
function evidenceFigure(row, heading){
 const doc=documents[row.document_index];
 const figure=node('figure',undefined,'evidence-source');
 figure.append(node('figcaption',heading),node('span',doc?.name||'Source unavailable','evidence-name'));
 figure.append(node('blockquote',(row.source_line?'OCR line '+row.source_line+': ':'')+(row.source_text||row.source),'ocr-line'));
 const url=preview[row.document_index];
 if(url){
   const img=node('img');img.src=url;img.alt='Original screenshot: '+doc.name;img.loading='lazy';
   const link=node('a','Open original image','original-image');link.href=url;link.target='_blank';link.rel='noopener';
   figure.append(img,link);
 }else{
   figure.append(node('small','No image in this demo. Upload fictional PNGs to compare originals.'));
 }
 return figure;
}
function reviewEvidence(row, index){
 const match=row.match_review, currencyMissing=row.currency_evidence==='needs_confirmation';
 if(!match&&!currencyMissing)return null;
 const panel=node('aside',undefined,'review-evidence');
 const title=node('h3','Check the source');title.id='evidence-title-'+index;
 panel.setAttribute('aria-labelledby',title.id);
 panel.append(title);
 if(currencyMissing)panel.append(node('p','Currency needs verification: the posted line has an amount but no visible INR, Rs or ₹ marker. Confirm only if the original shows it is in INR.','review-reason'));
 if(match){
   const related=rows[match.row_index], ref=related?.ref;
   const reason=match.type==='reference'
     ? 'Matching reference '+(ref||'')+': both rows show the same posted amount and reference. Keep only one if they are the same payment.'
     : 'Possible overlap: another screenshot has the same merchant, date and amount, but no matching reference. Check both originals before keeping both.';
   panel.append(node('p',reason,'review-reason'));
 }
 const sources=node('div',undefined,'evidence-sources');
 sources.append(evidenceFigure(row,'This row'));
 if(match&&rows[match.row_index])sources.append(evidenceFigure(rows[match.row_index],'Compare with row '+(match.row_index+1)));
 panel.append(sources);
 return panel;
}
function renderRows(){
 $('rows').replaceChildren();rows.forEach((r,i)=>{
   const box=node('article',undefined,'row');box.dataset.state=r.state;
   box.append(node('strong',String(i+1).padStart(2,'0')+' · '+({pending:'Needs review',accepted:'Confirmed',duplicate:'Possible duplicate · blocked',excluded:'Excluded'}[r.state])));
   const editor=node('div',undefined,'row-editor'),grid=node('div',undefined,'row-grid');
   const comparison=reviewEvidence(r,i);
   const layout=node('div',undefined,comparison?'review-layout':'row-layout');
   if(comparison)layout.append(comparison);
   layout.append(editor);box.append(layout);
   for(const [l,k,o] of [['Description','label'],[r.currency_evidence==='needs_confirmation'?'Amount (currency unverified)':'Amount (INR)','value'],['Evidence type','kind',kinds],['Date','date'],['Reference','ref']])
     grid.append(control(l,k,r,o,v=>{if(r[k]!==v){r[k]=v;r.provenance='user-confirmed edit';if(r.state==='accepted'){r.state='pending';box.dataset.state=r.state;box.firstChild.textContent=String(i+1).padStart(2,'0')+' · Needs review';}update();}}));
   editor.append(grid);
   if(!comparison)editor.append(node('p',r.source,'evidence'));
   if(r.warning)editor.append(node('p',r.warning,'warn'));
   const actions=node('div',undefined,'inline row-actions'),accept=node('button',r.state==='duplicate'?'Confirm as distinct':'Confirm row','primary'),edit=node('button','Edit row'),remove=node('button','Exclude');
   edit.onclick=()=>grid.querySelector('input').focus();
   let currencyCheck;
   if(r.currency_evidence==='needs_confirmation'){
     const lab=node('label',' I verified this amount is in INR'), field=node('input');
     field.type='checkbox';field.checked=Boolean(r.currency_confirmed);
     lab.className='currency-check';lab.prepend(field);editor.append(lab);currencyCheck=field;
   }
   const rowErrors=node('p',undefined,'warn');rowErrors.setAttribute('aria-live','polite');
   accept.onclick=()=>{if(cents(r.value)===null||!r.label.trim()){rowErrors.textContent='Enter a valid amount and description before confirming.';return;}
     if(currencyCheck&&!currencyCheck.checked){rowErrors.textContent='Verify the currency against the original before confirming this INR row.';return;}
     if(r.kind.startsWith('posted_')&&r.ref.trim()&&rows.some((q,j)=>j!==i&&q.state==='accepted'&&q.kind===r.kind&&cents(q.value)===cents(r.value)&&
       r.ref.trim().toLowerCase()===q.ref.trim().toLowerCase()&&
       (!r.date||!q.date||q.date===r.date)&&
       (!r.merchant||!q.merchant||r.merchant.trim().toLowerCase()===q.merchant.trim().toLowerCase()))){
       rowErrors.textContent='A matching posted row is already confirmed. Verify and distinguish the references before confirming both.';return;}
     if(r.state==='duplicate'&&!window.confirm('Verify that this represents a distinct transaction before confirming. Continue?'))return;
     if(r.needs_duplicate_review&&!window.confirm('A similar payment appears in another screenshot. Confirm only if you checked that this is not an overlap.'))return;
     if(currencyCheck){r.currency_confirmed=true;r.provenance=r.provenance.replace(/; INR user-confirmed$/, '')+'; INR user-confirmed';}
     r.state='accepted';renderRows();update();};
   remove.onclick=()=>{r.state='excluded';renderRows();update();};
   actions.append(accept,edit,remove);editor.append(actions,rowErrors);$('rows').append(box);
 });
}
const safe=s=>String(s||'Unknown').replace(/[\r\n]+/g,' ').replaceAll('|','\\|').replace(/[<>]/g,c=>c==='<'?'&lt;':'&gt;');
function update(){
 const ok=rows.filter(r=>r.state==='accepted'), pending=rows.filter(r=>r.state==='pending').length,dup=rows.filter(r=>r.state==='duplicate').length,excluded=rows.filter(r=>r.state==='excluded').length;
 const groups={};for(const r of ok)(groups[r.kind]??=[]).push(r);
 const sum=kind=>(groups[kind]||[]).reduce((a,r)=>a+(cents(r.value)||0),0);
 $('summary').textContent=ok.length+' confirmed · '+pending+' pending · '+dup+' suspected duplicate · '+excluded+' excluded';
 $('out').value=ok.length?[
 '# Purchase Screenshot to Ledger','', 'Currency: INR. Only reviewed and confirmed rows below. Dates and references may be unknown.','',
 'Posted debits: '+money(sum('posted_debit'))+' | Posted credits: '+money(sum('posted_credit'))+' | Net posted outflow: '+money(sum('posted_debit')-sum('posted_credit'))+' (calculated). Estimates and components excluded.','',
 ...Object.entries(kinds).flatMap(([k,v])=>!groups[k]?.length?[]:[
 '## '+v,'','| Date | Reference | Description | Amount (INR) | Evidence | Provenance |','|---|---|---|---:|---|---|',
 ...groups[k].map(r=>'| '+[r.date,r.ref,r.label,(cents(r.value)/100).toFixed(2),r.source,r.provenance].map(safe).join(' | ')+' |'),'']),
 '## Reconciliation notes','',pending+' pending, '+dup+' suspected duplicate and '+excluded+' excluded; none were exported. Match posted rows by bank reference before adding to an existing ledger. Never add the checkout total, price components or EMI schedule on top of posted entries.',
 ...documents.flatMap(d=>Object.keys(d.fields||{}).length?['','Source metadata (OCR, not row-approved): '+safe(d.name),...Object.entries(d.fields).map(([k,v])=>'- '+safe(k)+': '+safe(v)+' ('+safe(d.field_sources[k])+')')]:[])
 ].join('\n'):'';
 $('copy').disabled=$('download').disabled=!ok.length;$('copyStatus').textContent='';
}
async function process(docs,ticket){const b=await post('/extract',JSON.stringify(docs),'application/json');if(ticket!==capture)return;rows=b.rows;documents=b.documents;renderDocs();renderRows();update();}
$('extract').onclick=async()=>{
 const fs=[...$('files').files];if(!fs.length||fs.length>12){$('status').textContent='Choose between 1 and 12 screenshots.';return;}
 let ticket=++capture;clearPreviews();$('extract').disabled=true;$('status').textContent='Reading your screenshots locally…';
 try{const docs=[],errors=[];for(const f of fs){try{const b=await post('/ocr',f,'application/octet-stream');if(ticket!==capture)return;docs.push({name:f.name,text:b.text});preview.push(URL.createObjectURL(f));}catch(e){errors.push(f.name+': '+e.message);}}
 if(ticket!==capture)return;if(docs.length)await process(docs,ticket);
 if(ticket===capture)$('status').textContent=[docs.length+' screenshot(s) read.',...errors].join(' ');}
 catch(e){if(ticket===capture)$('status').textContent=e.message;}finally{$('extract').disabled=false;}
};
$('demo').onclick=async()=>{const ticket=++capture;clearPreviews();try{await process(demo,ticket);if(ticket===capture)$('status').textContent='Synthetic example · no real records. The example uses supplied OCR text; upload sample PNGs to test OCR.';}catch(e){$('status').textContent=e.message;}};
$('reset').onclick=()=>{capture++;clearPreviews();rows=[];documents=[];$('files').value='';$('status').textContent='Session cleared.';renderDocs();renderRows();update();};
$('add').onclick=()=>{rows.push({label:'',value:'',date:'',ref:'',kind:'unclassified',source:'Manual entry: compare to original evidence.',provenance:'user-confirmed',state:'pending'});renderRows();update();$('rows').lastChild.querySelector('input').focus();};
$('copy').onclick=async()=>{try{await navigator.clipboard.writeText($('out').value);$('copyStatus').textContent='Copied.';}catch{$('out').select();$('copyStatus').textContent='Use Ctrl+C to copy the selected text.';}};
$('download').onclick=()=>{const url=URL.createObjectURL(new Blob([$('out').value],{type:'text/markdown;charset=utf-8'}));const link=node('a');link.href=url;link.download='purchase-ledger.md';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('start').onclick=()=>{runStart=performance.now();runMode=$('mode').value;$('start').disabled=true;$('stop').disabled=false;$('mode').disabled=true;clock=setInterval(()=>{$('elapsed').textContent=((performance.now()-runStart)/1000).toFixed(1)+' s';},100);};
$('stop').onclick=()=>{clearInterval(clock);const d=((performance.now()-runStart)/1000).toFixed(1)+' s';$('elapsed').textContent=d;$('runs').append(node('p',runMode+': '+d));$('start').disabled=false;$('stop').disabled=true;$('mode').disabled=false;};
update();
