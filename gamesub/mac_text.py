"""Mirror the current caption, including its expiry, for OBS FreeType text sources."""
import os
from pathlib import Path
import tempfile
from threading import Event, Thread

class TextMirror:
    def __init__(self, view):
        self.path = Path.home() / 'Library/Application Support/GameSubMac/实时字幕.txt'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.done = Event()
        self.view = view
        self.previous = None
        self.write('')
        self.thread = Thread(target=self.watch, daemon=True)
        self.thread.start()

    def write(self, text):
        if self.previous == text:
            return
        with tempfile.NamedTemporaryFile(dir=self.path.parent, mode='w', encoding='utf-8',delete=False) as f:
            f.write(text)
        os.replace(f.name, self.path)
        self.previous = text

    def watch(self):
        while not self.done.wait(.1):
            state = self.view.snapshot()
            self.write(state.get('translated_text') or state.get('source_text') or '')

    def close(self):
        self.done.set()
        self.thread.join()
        self.write('')
