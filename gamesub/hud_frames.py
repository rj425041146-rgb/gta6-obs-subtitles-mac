"""Serialize requests to a lazy Qt helper, independent of the recognition thread."""
import hashlib
import json
from pathlib import Path
import select
import subprocess
import sys
import threading
import time


class HudFrames:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.retry_at = 0
        self.closed = False
        self.ready = False

    def stop(self):
        if self.process is not None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process.stdout.close()
            self.process = None
            self.ready = False

    def close(self):
        with self.lock:
            self.closed = True
            self.stop()

    def get(self, snapshot):
        with self.lock:
            if self.closed or self.retry_at > time.monotonic():
                return None
            try:
                if self.process is None:
                    script = Path(__file__).with_name("qml_hud.py")
                    self.process = subprocess.Popen([sys.executable, "-B", str(script)],
                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
                    self.started_at = time.monotonic()
                p = self.process
                if not self.ready:
                    if not select.select([p.stdout], [], [], .01)[0]:
                        if time.monotonic() - self.started_at > 90:
                            raise TimeoutError("Qt startup timed out")
                        return None
                    if p.stdout.readline(80).strip() != b"READY":
                        raise ValueError("Qt did not start")
                    self.ready = True
                p.stdin.write(json.dumps(snapshot).encode() + b"\n")
                p.stdin.flush()
                if not select.select([p.stdout], [], [], 5)[0]:
                    raise TimeoutError("HUD frame timed out")
                size, x, y = map(int, p.stdout.readline(80).split())
                if not 0 <= size <= 16 * 1024 * 1024:
                    raise ValueError("invalid HUD image length")
                png = p.stdout.read(size)
                if len(png) != size:
                    raise EOFError("incomplete HUD image")
                return png, x, y
            except (OSError, ValueError, EOFError) as exc:
                print(f"原版 HUD 暂不可用：{exc}", file=sys.stderr, flush=True)
                self.stop()
                self.retry_at = time.monotonic() + 10
                return None


def serve_frame(handler, frame):
    if frame is None:
        handler.send_error(503)
        return
    png, x, y = frame
    etag = '"' + hashlib.blake2s(png, digest_size=12).hexdigest() + f'-{x}-{y}"'
    unchanged = handler.headers.get("If-None-Match") == etag
    handler.send_response(304 if unchanged else 200 if png else 204)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("ETag", etag)
    if png and not unchanged:
        handler.send_header("Content-Type", "image/png")
        handler.send_header("Content-Length", str(len(png)))
        handler.send_header("X-Hud-X", str(x))
        handler.send_header("X-Hud-Y", str(y))
    handler.end_headers()
    if png and not unchanged:
        try:
            handler.wfile.write(png)
        except (BrokenPipeError, ConnectionResetError):
            pass
