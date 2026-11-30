from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from PIL import UnidentifiedImageError, Image
import argparse, json, subprocess
from ledger import ocr,batch
WEB=Path(__file__).resolve().parent/'web'
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def answer(self, code, body, content):
        self.send_response(code)
        self.send_header('Content-Type',content)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' blob: data:; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(body)
    def js(self, code, obj):
        self.answer(code,json.dumps(obj,ensure_ascii=False).encode(),'application/json; charset=utf-8')
    def trusted(self):
        valid={f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}
        host=self.headers.get('Host')
        return host in valid and self.headers.get('Origin') in (None,'http://'+str(host))
    def do_GET(self):
        if not self.trusted(): return self.js(403,{'error':'Local requests only.'})
        choices={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
        if self.path not in choices: return self.js(404,{'error':'Not found.'})
        name,content=choices[self.path]
        self.answer(200,(WEB/name).read_bytes(),content+'; charset=utf-8')
    def do_POST(self):
        if not self.trusted(): return self.js(403,{'error':'Local requests only.'})
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=10*1024*1024: return self.js(413,{'error':'Choose an image under 10 MB.'})
            data=self.rfile.read(size)
            if self.path=='/ocr' and self.headers.get('Content-Type')=='application/octet-stream':
                return self.js(200,{'text':ocr(data)})
            if self.path=='/extract' and self.headers.get('Content-Type')=='application/json':
                docs=json.loads(data)
                if not isinstance(docs,list) or not 1<=len(docs)<=12 or any(not isinstance(d,dict) or not isinstance(d.get('text'),str) or not isinstance(d.get('name'),str) or len(d['text'])>20000 or len(d['name'])>240 for d in docs): raise ValueError('Invalid document batch.')
                return self.js(200,batch(docs))
            self.js(404,{'error':'Not found.'})
        except (ValueError,UnidentifiedImageError,Image.DecompressionBombError): self.js(400,{'error':'Could not read the input. Use PNG, JPEG or WebP under 20 megapixels.'})
        except (RuntimeError,subprocess.TimeoutExpired): self.js(503,{'error':'OCR unavailable or timed out. Check that Tesseract and its English language pack are installed, or crop the image.'})
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('--port',type=int,default=8765)
    port=ap.parse_args().port
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as app:
        print(f'Ledger Review: http://127.0.0.1:{port}',flush=True); app.serve_forever()
