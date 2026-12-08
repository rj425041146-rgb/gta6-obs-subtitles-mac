from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json,threading
from .hud_frames import HudFrames, serve_frame
from pathlib import Path
HTML = Path(__file__).with_name('mac-overlay.html').read_text(encoding='utf-8')
HUD_MODEL = Path(__file__).with_name("hud").joinpath("hud-model.js").read_bytes()
LAYOUT = Path.home() / "Library/Application Support/GameSubMac/hud-layout.json"

DEFAULT_LAYOUT = json.loads(Path(__file__).with_name('hud').joinpath('default-layout.json').read_text(encoding='utf-8'))

def read_layout():
    try:
        if LAYOUT.stat().st_size <= 16384:
            return json.loads(LAYOUT.read_bytes())
    except (OSError, ValueError):
        pass
    return DEFAULT_LAYOUT

class Server:
    def __init__(self,display,host='127.0.0.1',port=8765):
        frames = self.frames = HudFrames()
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                p=self.path.partition('?')[0]
                if p=='/hud-frame':
                    serve_frame(self, frames.get(dict(display.snapshot(), hud_layout=read_layout())))
                    return
                if p=='/': body,typ=HTML.encode(),'text/html'
                elif p=='/hud-model.js': body,typ=HUD_MODEL,'text/javascript'
                elif p=='/state': body,typ=json.dumps(dict(display.snapshot(), hud_layout=read_layout()),ensure_ascii=False).encode(),'application/json'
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
        self.frames.close()
