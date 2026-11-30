"""Browser smoke test. Install Playwright and start app.py first."""
import os,re
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from holdout import make_screenshots
HERE=Path(__file__).parent
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844},accept_downloads=True)
    errors=[]; page.on('pageerror',lambda e:errors.append(str(e)))
    main='http://127.0.0.1:8765'
    requests=[]; page.on('request',lambda q:requests.append(q.url))
    page.goto(main)
    page.locator('#files').set_input_files([str(HERE/'screenshots'/n) for n in ['checkout.png','bank.png','overlap.png','partial.png','refund.png']])
    page.get_by_role('button',name='Extract and review').click()
    expect(page.locator('#status')).to_contain_text('5 screenshot(s) read.',timeout=35000)
    assert page.locator('#rows article').count()==7
    expect(page.locator('#copy')).to_be_disabled()
    estimate=page.locator('#rows article').nth(2)
    estimate.get_by_role('button',name='Confirm row').click()
    expect(page.locator('#out')).to_have_value(re.compile('Net posted outflow: ₹0.00'))
    posted=page.locator('#rows article').nth(3)
    posted.get_by_role('button',name='Confirm row').click()
    dup=page.locator('#rows article').nth(4)
    dup.get_by_role('button',name='Confirm as distinct').click()
    expect(dup.locator('p').last).to_contain_text('matching posted row')
    dup.get_by_role('button',name='Exclude').click()
    page.locator('#rows article').nth(5).get_by_role('button',name='Confirm row').click()
    refund=page.locator('#rows article').nth(6)
    refund.get_by_role('button',name='Confirm row').click()
    expect(page.locator('#out')).to_have_value(re.compile('Net posted outflow: ₹1692.75'))
    expect(page.locator('#out')).to_have_value(re.compile(r'\| Unknown \| BX-8034'))
    with page.expect_download() as dl:
        page.get_by_role('button',name='Download .md').click()
    assert dl.value.suggested_filename=='purchase-ledger.md'
    assert 'Net posted outflow: ₹1692.75' in Path(dl.value.path()).read_text(encoding='utf-8')
    page.get_by_role('button',name='Start timer').click()
    page.get_by_role('button',name='Stop',exact=True).click()
    expect(page.locator('#runs')).to_contain_text('Manual')
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    page.get_by_role('button',name='Clear session').click()
    expect(page.locator('#out')).to_have_value('')
    page.get_by_role('button',name='Try synthetic example').click()
    expect(page.locator('#summary')).to_contain_text('1 suspected duplicate')
    assert all(url.startswith(main+'/') or url.startswith('blob:'+main+'/') for url in requests),requests
    assert not errors,errors
    print('PASS: mobile-width browser upload, OCR, review, estimate separation, duplicate block, missing date, refund, Markdown download, timing, local-only network, clear, synthetic demo.')

# Currency-free candidates cannot enter the INR export without a named
# confirmation. Two equal rows in one statement still need independent review.
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':390,'height':844})
    page.goto('http://127.0.0.1:8765')
    page.locator('#files').set_input_files([str(HERE/'screenshots'/n) for n in ['no-prefix.png','equal-no-refs.png']])
    page.get_by_role('button',name='Extract and review').click()
    expect(page.locator('#rows article')).to_have_count(3,timeout=35000)
    amount=page.locator('#rows article').nth(0)
    amount.get_by_role('button',name='Confirm row').click()
    expect(amount.locator('p').last).to_contain_text('Verify the currency')
    expect(page.locator('#out')).to_have_value('')
    amount.get_by_role('checkbox',name='I verified this amount is in INR').check()
    amount.get_by_role('button',name='Confirm row').click()
    expect(page.locator('#out')).to_have_value(re.compile('INR user-confirmed'))
    for i in (1,2):
        page.locator('#rows article').nth(i).get_by_role('button',name='Confirm row').click()
    expect(page.locator('#out')).to_have_value(re.compile('Net posted outflow: ₹1010.10'))
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')

    make_screenshots()
    page.locator('#files').set_input_files([str(HERE/'holdout-screenshots'/n) for n in ['weak-cross-doc-a.png','weak-cross-doc-b.png']])
    page.get_by_role('button',name='Extract and review').click()
    expect(page.locator('#rows article')).to_have_count(2,timeout=35000)
    weak=page.locator('#rows article').nth(0)
    expect(weak.get_by_text('Similar payment in another screenshot',exact=False)).to_be_visible()
    page.once('dialog',lambda d:d.dismiss())
    weak.get_by_role('button',name='Confirm row').click()
    expect(page.locator('#out')).to_have_value('')
    page.once('dialog',lambda d:d.accept())
    weak.get_by_role('button',name='Confirm row').click()
    expect(page.locator('#out')).to_have_value(re.compile('Net posted outflow: ₹27.55'))
    print('PASS: bare amount blocked until INR confirmation; legitimate equal rows both export; cross-screenshot matches require acknowledgement.')
