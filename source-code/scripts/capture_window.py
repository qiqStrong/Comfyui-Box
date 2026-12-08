"""抓取指定标题窗口的截图（PrintWindow + PW_RENDERFULLCONTENT），并转成 PNG。

用于在没有浏览器 DevTools 的情况下确认 WebView2 实际渲染了什么。
"""

import ctypes
import struct
import sys
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

PW_RENDERFULLCONTENT = 0x00000002
DIB_RGB_COLORS = 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def find_windows(title_part: str):
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_proc(hwnd, _):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if title_part in buf.value and user32.IsWindowVisible(hwnd):
                found.append((hwnd, buf.value))
        return True

    user32.EnumWindows(enum_proc, 0)
    return found


def capture(hwnd: int, out_path: Path) -> None:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    hwnd_dc = user32.GetWindowDC(hwnd)
    mem_dc = gdi32.CreateCompatibleDC(hwnd_dc)
    bitmap = gdi32.CreateCompatibleBitmap(hwnd_dc, width, height)
    gdi32.SelectObject(mem_dc, bitmap)

    if not user32.PrintWindow(hwnd, mem_dc, PW_RENDERFULLCONTENT):
        user32.PrintWindow(hwnd, mem_dc, 0)

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0

    buf = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
    pixels = buf.raw

    row_size = width * 3
    padding = (4 - (row_size % 4)) % 4
    image_size = (row_size + padding) * height
    header = struct.pack("<2sIHHI", b"BM", 14 + 40 + image_size, 0, 0, 54)
    # 高度写负值：像素按 top-down 顺序写入，声明成 bottom-up 会上下颠倒
    info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 24, 0, image_size, 2835, 2835, 0, 0)

    bmp_path = out_path.with_suffix(".bmp")
    with open(bmp_path, "wb") as fp:
        fp.write(header + info)
        for y in range(height):
            row = bytearray()
            for x in range(width):
                offset = (y * width + x) * 4
                row += pixels[offset:offset + 3]
            fp.write(bytes(row) + b"\x00" * padding)

    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(hwnd, hwnd_dc)

    from PIL import Image

    with Image.open(bmp_path) as image:
        image.convert("RGB").save(out_path)
    print(f"saved: {out_path} ({width}x{height})")


if __name__ == "__main__":
    title = sys.argv[1] if len(sys.argv) > 1 else "Comfyui-Box-dev"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("run/dev/shot.png")
    targets = find_windows(title)
    print(f"matched: {targets}")
    if targets:
        capture(targets[0][0], out)
