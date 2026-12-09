"""静态资源引用校验

校验两件事，任一不满足即以非 0 退出：

1. **断链**：前端源码里写死的 ``/logo/...``、``/icons/...``、``/avatars/...``、
   ``/qr/...`` 引用，必须在 ``resource/img/`` 下真实存在。
   路径映射依据 ``frontend/vite.config.ts`` 的 ``publicDir: '../resource/img'``
   —— 该目录内容会被原样复制到 ``dist/`` 根，所以 URL 前缀 ``/`` 即对应
   ``resource/img/`` 根。

2. **孤儿**：``resource/img/`` 下的图片必须至少被一处引用，否则是随包垃圾。

排除项：``*.example.tsx`` / ``*.test.tsx`` / ``mocks/`` 属于开发期样例与假数据，
不参与校验（它们引用的占位图本就不该占用随包体积）。

用法：
    python scripts/check_static_assets.py            # 校验，有问题退出码 1
    python scripts/check_static_assets.py --verbose  # 同时打印通过项
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = SOURCE_ROOT / "frontend"
SRC_DIR = FRONTEND_DIR / "src"
IMG_ROOT = SOURCE_ROOT / "resource" / "img"

# URL 前缀（对应 resource/img 下的子目录）
ASSET_URL_RE = re.compile(r"""["']/(logo|icons|avatars|qr)/([^"'\s)]+)["']""")

# 图片扩展名（用于孤儿扫描）
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".ico"}

# 不参与断链校验的源码：开发期样例、测试、假数据
EXCLUDED_DIR_NAMES = {"mocks", "node_modules"}
EXCLUDED_FILE_MARKERS = (".example.", ".test.", ".spec.")

# 资源文件名模式（孤儿判定用 basename 全局搜索，后端 Python 引用也算）
ASSET_NAME_RE = re.compile(
    r"[A-Za-z0-9_\-.]+\.(?:png|jpe?g|webp|gif|svg|ico|onnx)",
    re.IGNORECASE,
)
SCAN_SUFFIXES = {".ts", ".tsx", ".html", ".css", ".py"}


def _is_excluded(path: Path) -> bool:
    """判断源码文件是否属于开发期样例/测试/假数据。"""
    if any(part in EXCLUDED_DIR_NAMES for part in path.parts):
        return True
    name = path.name
    return any(marker in name for marker in EXCLUDED_FILE_MARKERS)


def _rel_to_src(path: Path) -> str:
    """把绝对路径转成相对 src/ 的 posix 路径，便于匹配豁免名单。"""
    try:
        return path.relative_to(SRC_DIR).as_posix()
    except ValueError:
        return path.name


def collect_references() -> dict[str, list[str]]:
    """扫描前端源码，返回 {资源URL: [引用位置]}。"""
    refs: dict[str, list[str]] = {}
    targets = [SRC_DIR, FRONTEND_DIR / "index.html", FRONTEND_DIR / "floating.html"]

    for target in targets:
        files = [target] if target.is_file() else target.rglob("*")
        for file_path in files:
            if not file_path.is_file():
                continue
            if file_path.suffix not in {".ts", ".tsx", ".html", ".css"}:
                continue
            if _is_excluded(file_path):
                continue
            try:
                text = file_path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for match in ASSET_URL_RE.finditer(text):
                url = f"/{match.group(1)}/{match.group(2)}"
                line_no = text.count("\n", 0, match.start()) + 1
                refs.setdefault(url, []).append(f"{_rel_to_src(file_path)}:{line_no}")
    return refs


def check_broken(refs: dict[str, list[str]]) -> list[str]:
    """返回断链描述列表。"""
    broken = []
    for url, locations in sorted(refs.items()):
        if not (IMG_ROOT / url.lstrip("/")).is_file():
            broken.append(f"断链 {url}  ← {', '.join(locations)}")
    return broken


def collect_referenced_names() -> set[str]:
    """收集前后端源码中出现过的资源文件名（仅 basename）。

    孤儿判定不能用 URL 前缀匹配：``icon.ico`` / ``app-icon.png`` 由后端 Python
    按文件名引用，不走 ``/logo/...`` 这种前端 URL。
    """
    names: set[str] = set()
    scan_roots = [SRC_DIR, SOURCE_ROOT / "backend"]

    for root in scan_roots:
        if not root.is_dir():
            continue
        for file_path in root.rglob("*"):
            if not file_path.is_file() or file_path.suffix not in SCAN_SUFFIXES:
                continue
            if any(part in {".venv", "node_modules", "__pycache__"} for part in file_path.parts):
                continue
            try:
                text = file_path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            names.update(ASSET_NAME_RE.findall(text))
    return names


def check_orphans(referenced_names: set[str]) -> list[str]:
    """返回孤儿资源描述列表。"""
    orphans = []
    for file_path in sorted(IMG_ROOT.rglob("*")):
        if not file_path.is_file() or file_path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        if file_path.name not in referenced_names:
            rel = file_path.relative_to(IMG_ROOT).as_posix()
            orphans.append(f"孤儿 resource/img/{rel}  (未被任何源码引用)")
    return orphans


def main() -> int:
    parser = argparse.ArgumentParser(description="校验静态资源断链与孤儿")
    parser.add_argument("--verbose", action="store_true", help="同时打印通过项")
    args = parser.parse_args()

    if not IMG_ROOT.is_dir():
        print(f"[FAIL] 资源根目录不存在: {IMG_ROOT}")
        return 1

    refs = collect_references()
    broken = check_broken(refs)
    orphans = check_orphans(collect_referenced_names())

    if args.verbose:
        for url in sorted(refs):
            print(f"  OK   {url}")

    print(f"\n引用点 {len(refs)} 个，断链 {len(broken)} 个，孤儿 {len(orphans)} 个")
    for line in broken + orphans:
        print(f"  [FAIL] {line}")

    if broken or orphans:
        print("\n修复建议：断链补文件或改引用；孤儿删除或接入引用。")
        return 1

    print("  全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
