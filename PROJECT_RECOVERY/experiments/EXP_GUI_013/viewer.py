#!/usr/bin/env python3
"""Show one packed RGB8 frame in a private Qt virtual screen and save its verified readback to RAM."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

WIDTH, HEIGHT = 640, 480
FRAME_BYTES = WIDTH * HEIGHT * 3


def digest(data):
    return hashlib.sha256(data).hexdigest()


def render(raw, scratch):
    # Configure the private raster display before importing any GUI toolkit.
    for key in ('DISPLAY', 'WAYLAND_DISPLAY', 'SESSION_MANAGER', 'QT_PLUGIN_PATH', 'QT_QPA_PLATFORMTHEME',
                'QT_SCALE_FACTOR', 'QT_SCREEN_SCALE_FACTORS', 'QT_DEVICE_PIXEL_RATIO', 'QT_STYLE_OVERRIDE'):
        os.environ.pop(key, None)
    os.environ.update(QT_QPA_PLATFORM='offscreen', QT_OPENGL='software', QT_QUICK_BACKEND='software',
                      QT_QPA_OFFSCREEN_NO_GLX='1', QT_AUTO_SCREEN_SCALE_FACTOR='0', QT_SCALE_FACTOR='1',
                      QT_IM_MODULE='compose', QT_LINUX_ACCESSIBILITY_ALWAYS_ON='0',
                      DBUS_SESSION_BUS_ADDRESS='disabled:', XDG_RUNTIME_DIR=scratch, HOME=scratch,
                      XDG_CACHE_HOME=scratch, XDG_CONFIG_HOME=scratch, XDG_DATA_HOME=scratch)
    from PyQt5.QtCore import QBuffer, QIODevice, Qt
    from PyQt5.QtGui import QImage, QPixmap
    from PyQt5.QtWidgets import QApplication, QLabel

    QApplication.setAttribute(Qt.AA_DisableHighDpiScaling)
    app = QApplication(['limo-camera-viewer', '-platform', 'offscreen', '-style', 'Fusion'])
    if app.platformName() != 'offscreen':
        raise RuntimeError('private Qt display unavailable')
    source = QImage(raw, WIDTH, HEIGHT, WIDTH * 3, QImage.Format_RGB888)
    window = QLabel()
    window.setWindowTitle('LIMO camera')
    window.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
    window.setFixedSize(WIDTH, HEIGHT)
    window.setPixmap(QPixmap.fromImage(source))
    window.move(0, 0)
    window.show()
    app.processEvents()
    # Read the mapped window from the QPA screen, not the input pixmap.
    shot = app.primaryScreen().grabWindow(window.winId()).toImage().convertToFormat(QImage.Format_RGB888)
    if (shot.width(), shot.height(), shot.bytesPerLine()) != (WIDTH, HEIGHT, WIDTH * 3):
        raise RuntimeError('virtual display returned unexpected geometry')
    pixels = shot.constBits().asstring(FRAME_BYTES)
    if pixels != raw:
        raise RuntimeError('virtual screen pixels differ from the input frame')
    encoded = QBuffer()
    if not encoded.open(QIODevice.WriteOnly) or not shot.save(encoded, 'PNG'):
        raise RuntimeError('could not encode virtual screen readback')
    output = bytes(encoded.data())
    window.close()
    app.quit()
    return output, dict(renderer='Qt5 offscreen screen grab', platform=app.platformName(), width=WIDTH,
                        height=HEIGHT, input_rgb_sha256=digest(raw), rendered_rgb_sha256=digest(pixels),
                        pixels_match=True, png_sha256=digest(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='new PNG in a user-owned private directory under /dev/shm')
    args = parser.parse_args()
    folder = args.output.parent.resolve(strict=True)
    shm = Path('/dev/shm').resolve(strict=True)
    info = folder.stat()
    if shm not in folder.parents or info.st_dev != shm.stat().st_dev or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('output requires a private RAM directory under /dev/shm')
    output = folder / args.output.name
    raw = sys.stdin.buffer.read(FRAME_BYTES + 1)
    if len(raw) != FRAME_BYTES:
        raise ValueError('expected exactly 921600 packed RGB8 bytes')
    with tempfile.TemporaryDirectory(dir=shm) as scratch:
        png, receipt = render(raw, scratch)
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(png)
    except BaseException:
        output.unlink()
        raise
    print(json.dumps(receipt), flush=True)


if __name__ == '__main__':
    main()
