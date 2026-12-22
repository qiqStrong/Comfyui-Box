#!/usr/bin/env python3
"""静态检查未定义全局名（等价 pyflakes F821 的轻量离线替代）。

用法：python scripts/check_undefined_names.py [路径...]
默认检查 backend/src 与 backend/main.py。仅使用标准库 symtable。
"""

from __future__ import annotations

import builtins
import symtable
import sys
from pathlib import Path

BUILTIN_NAMES = set(dir(builtins)) | {"__file__", "__name__", "__package__", "__builtins__", "__doc__"}
SOURCE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TARGETS = [SOURCE_ROOT / "backend" / "src", SOURCE_ROOT / "backend" / "main.py"]


def check_file(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    try:
        top = symtable.symtable(source, str(path), "exec")
    except SyntaxError as exc:
        return [f"{path}:{exc.lineno}: SyntaxError: {exc.msg}"]
    module_names = {sym.get_name() for sym in top.get_symbols()}
    missing: dict[tuple[str, int | None], str] = {}

    def walk(table: symtable.SymbolTable, scope_name: str) -> None:
        for sym in table.get_symbols():
            if not sym.is_referenced():
                continue
            name = sym.get_name()
            if sym.is_global() and name not in module_names and name not in BUILTIN_NAMES:
                label = f"{scope_name}.{name}" if scope_name else name
                missing.setdefault((label, getattr(sym, "get_lineno", lambda: None)()), name)
        for child in table.get_children():
            walk(child, f"{scope_name}.{child.get_name()}" if scope_name else child.get_name())

    walk(top, "")
    return [f"{path}: 未定义名称 {name}（作用域 {label}）" for (label, _), name in sorted(missing.items())]


def main(argv: list[str]) -> int:
    targets = [Path(arg) for arg in argv] or [p for p in DEFAULT_TARGETS if p.exists()]
    files: list[Path] = []
    for target in targets:
        if target.is_dir():
            files.extend(sorted(p for p in target.rglob("*.py") if "__pycache__" not in p.parts and ".venv" not in p.parts))
        elif target.exists():
            files.append(target)
    problems: list[str] = []
    for file_path in files:
        problems.extend(check_file(file_path))
    if problems:
        print("\n".join(problems))
        print(f"发现 {len(problems)} 个未定义名称问题", file=sys.stderr)
        return 1
    print(f"未发现未定义名称（检查 {len(files)} 个文件）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
