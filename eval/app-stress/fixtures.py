"""Fictional stress fixtures, generated at run time. No real transactions.
CLI: python fixtures.py OUTDIR  -> writes the PNGs the browser stress script uploads."""
import io, random, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = {  # first existing file per family is used; families without a file are skipped
    'DejaVu Sans': ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/Library/Fonts/DejaVuSans.ttf'],
    'Roboto (Android UI)': ['/usr/share/fonts/truetype/roboto/unhinted/RobotoTTF/Roboto-Regular.ttf', '/usr/share/fonts/truetype/roboto/Roboto-Regular.ttf', 'C:/Windows/Fonts/Roboto-Regular.ttf'],
    'Noto Sans': ['/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf', '/usr/share/fonts/noto/NotoSans-Regular.ttf'],
    'Segoe UI (Windows)': ['C:/Windows/Fonts/segoeui.ttf'],
    'Nirmala UI (Windows)': ['C:/Windows/Fonts/Nirmala.ttf', 'C:/Windows/Fonts/Nirmala.ttc'],
    'Arial': ['C:/Windows/Fonts/arial.ttf', '/System/Library/Fonts/Supplemental/Arial.ttf', '/Library/Fonts/Arial.ttf'],
}
NOTICE = 'SYNTHETIC TEST FIXTURE - NOT A REAL TRANSACTION'

def fonts():
    return {fam: next(p for p in paths if Path(p).is_file()) for fam, paths in FONT_CANDIDATES.items() if any(Path(p).is_file() for p in paths)}

def default_font():
    f = fonts()
    if not f: raise SystemExit('No TrueType font found; install DejaVu Sans or edit FONT_CANDIDATES.')
    return next(iter(f.values()))

def has_glyph(path, ch, size=28):
    """True when the font draws ch differently from its missing-glyph box."""
    ft = ImageFont.truetype(path, size)
    return bytes(ft.getmask(ch)) != bytes(ft.getmask('\ue000'))

def png(img):
    b = io.BytesIO(); img.save(b, 'PNG'); return b.getvalue()

def phone_jpeg(img, scale=.7, quality=55):
    b = io.BytesIO(); img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.BILINEAR).save(b, 'JPEG', quality=quality); return b.getvalue()

def render(lines, font=None, size=28, width=900, mode='RGB', bg='white', fg='#192a43', lh=None):
    font = font or default_font(); f, fb = ImageFont.truetype(font, size), ImageFont.truetype(font, size + 4)
    lh = lh or int(size * 1.8); img = Image.new(mode, (width, 40 + lh * len(lines)), bg); d = ImageDraw.Draw(img)
    for i, l in enumerate(lines): d.text((30, 20 + i * lh), l, font=fb if i == 0 else f, fill=fg)
    return img

def statement(n_tx, width=1080, line_h=70, size=34, header=('BANK STATEMENT', 'Merchant: Various', 'Transaction ID: ST-0001', 'Payment date: 2026-11-28'), seed=7):
    """Multi-transaction statement; each line is a distinct transaction with its own UPI number."""
    rnd = random.Random(seed); merch = ['DEMOKART', 'BIRCH DIGITAL', 'SAMPLE TOOLS', 'EXAMPLE STUDIO', 'NORTH SHOP', 'PAPER WORKS']
    tx = [f'{28 - (i // 15) % 27:02d} Nov 2026  UPI {rnd.choice(merch)} {1000 + i}  Posted debit INR {rnd.choice([99, 149, 499, 1299, 2350, 12999]) + rnd.choice([0, .5, .55, .99]):,.2f}' for i in range(n_tx)]
    while ImageFont.truetype(default_font(), size).getlength(max(tx, key=len)) > width - 60: size -= 1  # never clip a line
    return render(list(header) + tx + [NOTICE], size=size, width=width, lh=line_h), list(header), tx

def upi_success():
    """Typical UPI 'payment successful' screen layout: big rupee amount, labels the parser does not know."""
    reg = default_font(); img = Image.new('RGB', (1080, 1300), 'white'); d = ImageDraw.Draw(img); y = 120
    for t, s in [('Payment successful', 44), ('₹1,317.55', 72), ('Paid to DemoKart', 38), ('28 Nov 2026, 10:15 am', 34), ('UPI transaction ID: 412345678901', 34), ('Debited from: XXXX 1234', 34), (NOTICE, 22)]:
        ft = ImageFont.truetype(reg, s); d.text(((1080 - d.textlength(t, font=ft)) / 2, y), t, font=ft, fill='#1b1b1f'); y += s + 70
    return img

def tall_statement():
    img, _, tx = statement(400, width=1080, line_h=45, size=24)
    return img, tx

if __name__ == '__main__':
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    tall_statement()[0].save(out / 'tall-statement.png')
    statement(30)[0].save(out / 'phone-statement.png')
    upi_success().save(out / 'upi-success.png')
    print(out)
