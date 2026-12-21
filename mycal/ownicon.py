"""내 아이콘: 사용자가 고른 그림을 앱 아이콘으로 쓴다. 저장 폴더에만 두므로 업데이트해도 남고, 배포되지 않는다."""
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QIcon, QImage, QImageReader, QPainter

FILES = "아이콘이나 그림 (*.ico *.png *.jpg *.jpeg *.bmp *.webp)"
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def path(folder):
    return Path(folder) / "icon.ico"


def get(folder, default):
    """내 아이콘이 있으면 그것, 없으면 기본 아이콘."""
    own = QIcon(str(path(folder))) if path(folder).exists() else QIcon()
    return QIcon(str(default)) if own.isNull() or not own.availableSizes() else own


def _png(image, size):
    small = image.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    page = QImage(size, size, QImage.Format_ARGB32)
    page.fill(Qt.transparent)
    p = QPainter(page)
    p.drawImage((size - small.width()) // 2, (size - small.height()) // 2, small)
    p.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    page.save(buffer, "PNG")
    return bytes(data)


def choose(folder, source):
    """고른 그림을 아이콘 파일로 저장한다. 읽을 수 없는 그림이면 False."""
    reader = QImageReader(str(source))
    reader.setDecideFormatFromContent(True)
    if reader.format() == b"ico":
        if reader.read().isNull():
            return False
        shutil.copyfile(source, path(folder))
        return True
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        return False
    pages = [_png(image, s) for s in SIZES]
    head, at = struct.pack("<HHH", 0, 1, len(pages)), 6 + 16 * len(pages)
    for size, data in zip(SIZES, pages):
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    path(folder).write_bytes(head + b"".join(pages))
    return True


def reset(folder):
    path(folder).unlink(missing_ok=True)


def dress_shortcuts(folder, name):
    """바탕화면과 시작 메뉴의 바로가기 아이콘도 맞춘다."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    script = """
$shell = New-Object -ComObject WScript.Shell
foreach ($place in 'Desktop', 'Programs') {
  $file = [IO.Path]::Combine([Environment]::GetFolderPath($place), $env:APP_NAME + '.lnk')
  if (Test-Path -LiteralPath $file) { $link = $shell.CreateShortcut($file); $link.IconLocation = $env:APP_ICON + ',0'; $link.Save() }
}
Add-Type -Namespace Win -Name Shell -MemberDefinition '[DllImport("shell32.dll")] public static extern void SHChangeNotify(int e, uint f, IntPtr a, IntPtr b);'
[Win.Shell]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
"""
    import base64
    icon = path(folder) if path(folder).exists() else sys.executable
    subprocess.Popen(["powershell", "-NoProfile", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode()],
                     env={**os.environ, "APP_NAME": name, "APP_ICON": str(icon)}, creationflags=0x08000000)
