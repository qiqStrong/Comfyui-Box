#!/usr/bin/env python
"""
日志安全检查工具
扫描代码中可能存在的敏感信息泄露到日志的风险点
"""

import re
import sys
from pathlib import Path
from typing import List, Tuple


# 高风险模式（必须修复）
CRITICAL_PATTERNS = [
    # 完整配置对象输出
    (r'logger\.\w+\(.*f["\'].*\{(settings|config|api_config|updates)\}',
     "直接输出配置对象（可能含密钥）"),

    # 明文密钥记录
    (r'logger\.\w+\(.*f["\'].*\{.*(?:token|api_key|password|secret)\}',
     "可能输出明文密钥"),

    # JSON dumps 完整配置
    (r'logger\.\w+\(.*json\.dumps\((config|settings)',
     "JSON dumps 完整配置"),
]

# 警告模式（需人工审查）
WARNING_PATTERNS = [
    # 变量名可疑
    (r'logger\.(?:info|debug)\(.*f["\'].*\{(\w*config\w*|\w*settings\w*)\}',
     "变量名含 config/settings，请确认已脱敏"),
]


def scan_file(file_path: Path) -> List[Tuple[int, str, str]]:
    """
    扫描单个文件

    Returns:
        List of (line_number, severity, message)
    """
    issues = []

    try:
        content = file_path.read_text(encoding='utf-8')
        lines = content.split('\n')

        for i, line in enumerate(lines, start=1):
            # 跳过注释行
            if line.strip().startswith('#'):
                continue

            # 检查严重问题
            for pattern, desc in CRITICAL_PATTERNS:
                if re.search(pattern, line, re.IGNORECASE):
                    issues.append((i, 'CRITICAL', desc))

            # 检查警告问题
            for pattern, desc in WARNING_PATTERNS:
                if re.search(pattern, line, re.IGNORECASE):
                    # 排除已经用 sanitize_for_log 包装的
                    if 'sanitize_for_log' not in line:
                        issues.append((i, 'WARNING', desc))

    except Exception as e:
        print(f"⚠️  无法读取 {file_path}: {e}", file=sys.stderr)

    return issues


def scan_directory(root_dir: Path, extensions: List[str]) -> dict:
    """
    递归扫描目录

    Returns:
        {file_path: [(line, severity, message), ...]}
    """
    results = {}

    for ext in extensions:
        for file_path in root_dir.rglob(f'*{ext}'):
            # 跳过测试文件和虚拟环境
            if '.venv' in file_path.parts or '__pycache__' in file_path.parts:
                continue
            if 'test_' in file_path.name:
                continue

            issues = scan_file(file_path)
            if issues:
                results[file_path] = issues

    return results


def main():
    """主函数"""
    # 确定扫描根目录
    script_dir = Path(__file__).parent
    backend_src = script_dir.parent / 'backend' / 'src'

    if not backend_src.exists():
        print(f"❌ 源码目录不存在: {backend_src}", file=sys.stderr)
        sys.exit(1)

    print("🔍 开始扫描日志安全问题...")
    print(f"📂 扫描目录: {backend_src}")
    print()

    # 扫描 Python 文件
    results = scan_directory(backend_src, ['.py'])

    if not results:
        print("✅ 未发现日志安全问题")
        return 0

    # 分类统计
    critical_count = 0
    warning_count = 0

    for file_path, issues in sorted(results.items()):
        rel_path = file_path.relative_to(backend_src.parent)
        print(f"\n📄 {rel_path}")

        for line_no, severity, message in issues:
            icon = "🔴" if severity == "CRITICAL" else "⚠️ "
            print(f"  {icon} 行 {line_no}: [{severity}] {message}")

            if severity == "CRITICAL":
                critical_count += 1
            else:
                warning_count += 1

    # 输出统计
    print("\n" + "=" * 70)
    print(f"🔴 严重问题: {critical_count} 处（必须修复）")
    print(f"⚠️  警告: {warning_count} 处（需人工审查）")

    if critical_count > 0:
        print("\n❌ 发现严重安全问题，请修复后再提交")
        print("💡 修复建议：使用 sanitize_for_log() 脱敏配置对象")
        print("   详见: source-code/backend/LOGGING_SECURITY.md")
        return 1
    elif warning_count > 0:
        print("\n⚠️  发现潜在风险点，请人工审查")
        return 0
    else:
        print("\n✅ 检查通过")
        return 0


if __name__ == "__main__":
    sys.exit(main())
