"""Render the upstream HUD on demand. The recognizer owns this process's stdin."""
import json
import os
from pathlib import Path
import sys
import threading
import time

os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software", QT_SCALE_FACTOR="1")
from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QGuiApplication, QImage
from PySide6.QtQuick import QQuickView
import numpy as np


def hud_state(s):
    captions = []
    for c in s.get("channels") or [s]:
        source = c.get("source_kind") or c.get("channel")
        original, translation = c.get("source_text"), c.get("translated_text")
        if not (original or translation):
            continue
        captions.append(dict(source="radio" if source == "broadcast" else source,
                             original=original or "", translation=translation or "",
                             audioId=c.get("audio_id"), speakerRole=c.get("speaker_role"),
                             provisional=c.get("provisional", False), presentationId=c.get("presentation_id"),
                             updatedAt=c.get("capture_timestamp")))
    music = None
    if song := s.get("song"):
        music = dict(audioId=song.get("audio_id"), title=song.get("title"), artist=song.get("artist"),
                     currentIndex=song.get("current_index", -1), positionSeconds=song.get("position_seconds", 0),
                     cues=[dict(index=c["index"], original=c.get("original"), translation=c.get("translation"),
                                startSeconds=c.get("start_seconds"), endSeconds=c.get("end_seconds"))
                           for c in song.get("cues", [])])
    return dict(caption={"channels": captions} if captions else None, music=music,
                policeStatus=s.get("police"), timeSeconds=time.monotonic(),
                customLayout=s.get("hud_layout"), displayMode=0)


class Renderer(QObject):
    requested = Signal(str)
    finished = Signal()

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.requested.connect(self.update)
        self.finished.connect(QGuiApplication.quit)

    @Slot(str)
    def update(self, line):
        self.view.rootObject().setProperty("hudState", hud_state(json.loads(line)))
        QTimer.singleShot(18, self.frame)

    def frame(self):
        root = self.view.rootObject()
        payload = b""
        x = y = 0
        if root.property("hasContent"):
            im = self.view.grabWindow().convertToFormat(QImage.Format.Format_RGBA8888)
            if im.isNull():
                raise RuntimeError("Qt returned an empty offscreen image")
            alpha = np.frombuffer(im.constBits(), np.uint8).reshape(im.height(), im.bytesPerLine())[:,3:im.width()*4:4]
            rows, cols = np.flatnonzero(alpha.any(axis=1)), np.flatnonzero(alpha.any(axis=0))
            if rows.size and cols.size:
                x, y = int(cols[0]), int(rows[0])
                tile = im.copy(x, y, int(cols[-1])-x+1, int(rows[-1])-y+1)
                data = QByteArray()
                buf = QBuffer(data)
                buf.open(QIODevice.OpenModeFlag.WriteOnly)
                if not tile.save(buf,"PNG"):
                    raise RuntimeError("Qt could not encode the HUD tile")
                payload = bytes(data)
        out = sys.stdout.buffer
        out.write(f"{len(payload)} {x} {y}\n".encode() + payload)
        out.flush()

    def listen(self):
        for line in sys.stdin:
            self.requested.emit(line)
        self.finished.emit()


def main():
    app = QGuiApplication(sys.argv)
    view = QQuickView()
    view.setColor(QColor("transparent"))
    view.setResizeMode(QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(1920,1080)
    view.setSource(QUrl.fromLocalFile(str(Path(__file__).resolve().parent / "hud/qml/Hud.qml")))
    if view.rootObject() is None:
        return 1
    view.show()
    print("READY", flush=True)
    renderer = Renderer(view)
    threading.Thread(target=renderer.listen, daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
