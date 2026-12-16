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


def validate_packaged_resources(internal_or_exe_dir: Path) -> Tuple[bool, list]:
    """
    打包产物验证：检查 _internal/resource 下必需文件

    Args:
        internal_or_exe_dir: exe 所在目录 或 _internal 目录本身

    Returns:
        (通过, 检查结果列表)，失败时结果列表包含错误描述
    """
    # 识别目录
    if internal_or_exe_dir.name == "Comfyui-Box":
        internal = internal_or_exe_dir / "_internal"
    else:
        internal = internal_or_exe_dir

    errors = []

    # 检查 _internal 本身存在
    if not internal.is_dir():
        return False, [f"_internal 目录不存在: {internal}"]

    # 必需资源清单（格式：相对路径 → 描述）
    required = {
        "dist": "前端构建产物目录",
        "resource/config": "配置模板目录",
        "resource/models": "模型目录",
        "resource/img/logo": "品牌标识目录（icon.ico、favicon.ico）",
    }

    for rel_path, desc in required.items():
        full_path = internal / rel_path
        if not full_path.exists():
            errors.append(f"缺失 {rel_path:<35} ({desc})")

    # 检查前端构建产物
    index_html = internal / "dist" / "index.html"
    if not index_html.exists():
        errors.append(f"缺失 dist/index.html                   (前端主入口)")

    # 检查必要图标
    for icon_file in ["icon.ico", "favicon.ico"]:
        icon_path = internal / "resource" / "img" / "logo" / icon_file
        if not icon_path.exists():
            errors.append(f"缺失 resource/img/logo/{icon_file:<20} (窗口/网页图标)")

    return len(errors) == 0, errors


def main() -> int:
    parser = argparse.ArgumentParser(description="校验静态资源断链与孤儿")
    parser.add_argument("--verbose", action="store_true", help="同时打印通过项")
    parser.add_argument("--packaged", type=str, default=None,
                        help="检查打包产物：传入 exe 目录或 _internal 目录路径")
    args = parser.parse_args()

    # 模式 1：打包产物验证
    if args.packaged:
        packaged_path = Path(args.packaged).resolve()
        ok, errors = validate_packaged_resources(packaged_path)

        print("=" * 60)
        print(f"[打包产物验证] {packaged_path}")
        print("=" * 60)

        if errors:
            for err in errors:
                print(f"  [FAIL] {err}")
            print("\n打包产物资源不完整，退出")
            return 1

        print("  [✓] 所有必需资源已打包")
        return 0

    # 模式 2：源码资源校验（原有逻辑）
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
