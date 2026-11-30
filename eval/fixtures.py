"""Fictional screenshots only; no text from private transactions."""
import random
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageFilter
HERE=Path(__file__).parent
DATA={
'checkout':['CHECKOUT SUMMARY','Marketplace: DemoKart','Seller: Birch Digital','Product: USB-C adapter','Quantity: 1','Order ID: DEM-218','Order date: 2026-11-21','Subtotal INR 1,230.00','Shipping INR 70.00','Estimated checkout total INR 1,300.00'],
'bank':['BANK STATEMENT','Merchant: DemoKart','Transaction ID: BZ-7102','Payment date: 2026-11-24','Posted card debit INR 1,317.55'],
'overlap':['CARD STATEMENT','Merchant: DemoKart','Transaction ID: BZ-7102','Posted card debit INR 1,317.55'],
'partial':['CARD STATEMENT','Merchant: Sample Tools','Transaction ID: BX-8034','Posted card debit INR 780.20'],
'schedule':['EMI SCHEDULE','Order ID: QF-210','Order date: 19 Nov 2026','First scheduled debit INR 3,005.50','Estimated processing fee INR 177.00'],
'refund':['CARD STATEMENT','Merchant: Birch Digital','Transaction ID: RF-6408','Payment date: 25 November 2026','Posted refund INR 405.00'],
'pending':['CARD STATEMENT','Merchant: Birch Digital','Transaction ID: PT-2950','Payment date: 2026-11-25','Pending authorisation INR 980.00'],
'split':['BANK STATEMENT','Merchant: Example Maker','Transaction ID: LM-4001','Payment date: 2026-11-26','Posted debit INR 3,120.19','Total due INR 5,110.40'],
'multivalue':['ORDER SUMMARY','Order ID: PQ-440','Order date: 2026-11-23','Unit price INR 400.00  List price INR 600.00'],
'dark':['CARD STATEMENT','Merchant: Example Studio','Transaction ID: UV-1420','Payment date: 2026-11-27','Posted debit INR 71.09']
}
def render(name, lines):
    size=(940,150+len(lines)*50)
    dark=name=='dark'
    bg='#202329' if dark else '#f1f5fa'; card='#292e36' if dark else '#ffffff'; fg='#e2e8f0' if dark else '#192a43'
    img=Image.new('RGB',size,bg); d=ImageDraw.Draw(img)
    d.rounded_rectangle((24,22,size[0]-24,size[1]-23),radius=19,fill=card)
    css='/usr/share/fonts/truetype/dejavu/'
    try:
        heading=ImageFont.truetype(css+'DejaVuSans-Bold.ttf',33)
        body=ImageFont.truetype(css+'DejaVuSans.ttf',28)
        foot=ImageFont.truetype(css+'DejaVuSans.ttf',17)
    except OSError: heading=body=foot=ImageFont.load_default(size=27)
    for i,line in enumerate(lines): d.text((62,51+i*50),line,font=heading if not i else body,fill=fg)
    d.text((62,size[1]-68),'SYNTHETIC TEST FIXTURE • NOT A REAL TRANSACTION',font=foot,fill='#a6b2c2' if dark else '#526682')
    if name=='overlap': img=img.crop((20,17,size[0]-23,size[1]-35))
    if name=='dark': img=img.resize((680,round(img.height*680/img.width))).filter(ImageFilter.GaussianBlur(.45))
    return img
if __name__=='__main__':
    out=HERE/'screenshots';out.mkdir(exist_ok=True)
    for k,v in DATA.items(): render(k,v).save(out/(k+'.png'))
