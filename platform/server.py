import json
import mimetypes
import os
import shutil
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,quote
import engine
import workers

class Handler(BaseHTTPRequestHandler):
    def local(self):
        return self.headers.get('Host','') in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}

    def write_json(self,status,payload):
        raw=json.dumps(payload,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)

    def do_GET(self):
        if not self.local():return self.send_error(403)
        path=urlsplit(self.path).path
        if path=='/api/state':
            data=engine.state();data['workflows']=[engine.VERSION];data['nodes']=self.server.legacy;data['tools']=self.server.tools
            return self.write_json(200,data)
        if path in ('/','/client.js'):
            p=engine.ROOT/('index.html' if path=='/' else 'client.js');mime='text/html' if path=='/' else 'application/javascript'
            raw=p.read_bytes();self.send_response(200);self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
        if path.startswith('/files/') and path[7:].isdigit():
            with engine.connection() as db:
                row=db.execute('SELECT * FROM files WHERE id=?',(int(path[7:]),)).fetchone()
            if row:
                p=engine.Path(row['path']).resolve()
                if not p.is_relative_to(engine.FILES/row['run']) or not p.is_file():return self.send_error(404)
                typ=mimetypes.guess_type(p.name)[0] or 'application/octet-stream'
                inline=typ in ('image/png','image/jpeg','image/webp','image/gif','audio/wav','audio/ogg','audio/x-wav','video/mp4') or p.suffix.lower() in ('.md','.txt','.log','.json')
                if inline and p.suffix.lower() in ('.md','.txt','.log','.json'):typ='text/plain; charset=utf-8'
                self.send_response(200);self.send_header('Content-Type',typ)
                self.send_header('Content-Security-Policy',"sandbox; default-src 'none'");self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Disposition',('inline' if inline else 'attachment')+"; filename*=UTF-8''"+quote(p.name))
                self.send_header('Content-Length',str(p.stat().st_size));self.end_headers()
                with p.open('rb') as f:shutil.copyfileobj(f,self.wfile)
                return
        self.send_error(404)

    def do_POST(self):
        if not self.local() or self.headers.get('Origin') not in (None,'http://'+self.headers['Host']):return self.send_error(403)
        if self.path!='/api/action':return self.send_error(404)
        if self.headers.get_content_type()!='application/json':return self.send_error(415)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=100*1024*1024:return self.send_error(413)
            data=json.loads(self.rfile.read(n))
            result=engine.command(data)
        except (ValueError,TypeError,KeyError,OSError) as exc:return self.write_json(409,{'error':str(exc)})
        return self.write_json(200,result)

def serve(nodes):
    server=ThreadingHTTPServer(('127.0.0.1',int(os.getenv('AUTO_BP_PORT','8765'))),Handler)
    engine.DATA.mkdir(parents=True,exist_ok=True)
    # Keep one scheduler per database, including when a second port is selected.
    lock=(engine.DATA/'scheduler.lock').open('a+b')
    if os.name=='nt':
        import msvcrt
        if not lock.tell():lock.write(b'1');lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    engine.init()
    if os.name=='nt':
        from open_unity import register
        register()
    server.legacy=nodes;server.tools=workers.environment()
    threading.Thread(target=workers.dispatch,daemon=True,name='auto-bp-workers').start()
    server.serve_forever()

