from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,threading
from pathlib import Path
HTML = Path(__file__).with_name('mac-overlay.html').read_text(encoding='utf-8')
class Server:
    def __init__(self,display,host='127.0.0.1',port=8765):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                p=self.path.partition('?')[0]
                if p=='/': body,typ=HTML.encode(),'text/html'
                elif p=='/state': body,typ=json.dumps(display.snapshot(),ensure_ascii=False).encode(),'application/json'
                else: self.send_error(404); return
                self.send_response(200); self.send_header('Content-Type',typ+'; charset=utf-8')
                self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(len(body))); self.end_headers()
                try: self.wfile.write(body)
                except (BrokenPipeError,ConnectionResetError): pass
            def log_message(self,*args): pass
        self.http=ThreadingHTTPServer((host,port),Handler)
        try:
            threading.Thread(target=self.http.serve_forever,kwargs={'poll_interval':.1},daemon=True).start()
        except RuntimeError:
            self.http.server_close()
            raise
    def close(self):
        if hasattr(self, "text_mirror"):
            self.text_mirror.close()
        self.http.shutdown(); self.http.server_close()
