"""spec 注解与打包规则一致性检查

验证 build_exe.spec 中的 [必需] 标注与 check_static_assets.py 的 required 字典一致。

用法：
    python scripts/check_spec_annotations.py source-code/build_exe.spec
"""

import re
import sys
from pathlib import Path
from typing import Set


def extract_required_from_spec(spec_path: Path) -> Set[str]:
    """从 build_exe.spec 中提取所有 [必需] 标注的资源路径"""
    content = spec_path.read_text(encoding="utf-8")
    # 匹配 ('path', 'path'),  # [必需] 描述
    pattern = r"\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"][^'\"]*['\"]\s*\),?\s*#\s*\[必需\]"
    matches = re.findall(pattern, content)
    return set(matches)


def extract_required_from_validation(validation_path: Path) -> Set[str]:
    """从 check_static_assets.py 的 validate_packaged_resources 函数中提取 required 字典"""
    content = validation_path.read_text(encoding="utf-8")
    func_match = re.search(
        r"def validate_packaged_resources.*?required\s*=\s*\{(.*?)\}",
        content,
        re.DOTALL,
    )
    if not func_match:
        return set()

    required_block = func_match.group(1)
    # 从 {"resource/config": "描述"} 提取键
    pattern = r'["\']([^"\']+?)["\']\s*:\s*["\']'
    matches = re.findall(pattern, required_block)
    return set(matches)


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: python scripts/check_spec_annotations.py source-code/build_exe.spec")
        return 1

    spec_path = Path(sys.argv[1]).resolve()
    if not spec_path.exists():
        print(f"[FAIL] spec 文件不存在: {spec_path}")
        return 1

    source_root = spec_path.parent
    validation_path = source_root / "scripts" / "check_static_assets.py"

    if not validation_path.exists():
        print(f"[FAIL] 验证脚本不存在: {validation_path}")
        return 1

    spec_required = extract_required_from_spec(spec_path)
    validation_required = extract_required_from_validation(validation_path)

    print("=" * 70)
    print("[spec 注解一致性检查]")
    print("=" * 70)
    print(f"spec 中 [必需] 标注:        {len(spec_required)} 项")
    print(f"validation 中 required:   {len(validation_required)} 项")

    errors = []

    # spec 中有但 validation 没有
    missing_in_validation = spec_required - validation_required
    if missing_in_validation:
        for path in sorted(missing_in_validation):
            errors.append(f"[FAIL] {path:<35} 在 spec 标注但未在 validation 中定义")

    # validation 中有但 spec 没有
    missing_in_spec = validation_required - spec_required
    if missing_in_spec:
        for path in sorted(missing_in_spec):
            errors.append(f"[FAIL] {path:<35} 在 validation 中定义但未在 spec 标注")

    if errors:
        for err in errors:
            print(err)
        print("\n修复：确保 build_exe.spec 中的 [必需] 标注与 validate_packaged_resources 保持同步")
        return 1

    print("\n  [✓] spec 注解与 validation 规则一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
