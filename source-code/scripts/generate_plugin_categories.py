"""
离线生成插件分类映射表

扫描指定 ComfyUI custom_nodes 目录，结合分类规则、CNR 注册表描述与人工修正表，
为已安装插件生成随包映射表 resource/config/plugin_categories.json 的 mapping 段。

用法（在 source-code 目录下）：
    python scripts/generate_plugin_categories.py --custom-nodes "F:/comfyUI/.../custom_nodes" --write
    python scripts/generate_plugin_categories.py --custom-nodes "..." --report out.json   # 只输出报告

人工修正表：scripts/plugin_category_curations.json
    {
      "plugin-dir-name 或 github.com/owner/repo": {
        "category": "video", "tags": ["视频生成"], "summary": "一句话说明"
      }
    }
修正表优先级高于规则打分；新增/改名插件可直接往里追加条目后重新运行 --write。
"""

import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional

_SCRIPT_DIR = Path(__file__).resolve().parent
_SOURCE_ROOT = _SCRIPT_DIR.parent
_SOURCE_CODE_ROOT = _SOURCE_ROOT.parent
for _p in (str(_SOURCE_ROOT), str(_SOURCE_CODE_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.src.core.plugin.plugin_classifier import PluginClassifier, normalize_repo_url, normalize_dir_name, strip_markup  # noqa: E402
from backend.src.core.plugin.plugin_readme import find_readme_file, extract_summary_from_readme  # noqa: E402

SUMMARY_MAX_CHARS = 160


def read_git_url(plugin_dir: Path) -> str:
    """从 .git/config 读取 origin 远端地址"""
    config_file = plugin_dir / '.git' / 'config'
    if not config_file.exists():
        return ''
    try:
        text = config_file.read_text(encoding='utf-8', errors='replace')
        match = re.search(r'url\s*=\s*(\S+)', text)
        return match.group(1) if match else ''
    except OSError:
        return ''


def load_registry_index(registry_path: Path) -> Dict[str, dict]:
    """构建 归一化仓库URL -> 注册表条目 索引"""
    if not registry_path.exists():
        return {}
    try:
        items = json.loads(registry_path.read_text(encoding='utf-8'))
    except Exception:
        return {}
    index: Dict[str, dict] = {}
    for item in items if isinstance(items, list) else []:
        repo = normalize_repo_url(item.get('repository'))
        if repo:
            index.setdefault(repo, item)
    return index


def normalize_summary(text: str) -> str:
    # 先清理 HTML 标签/实体再截断，避免截断后留下半个标签被写进映射表
    summary = ' '.join(strip_markup(str(text or '')).split())
    if len(summary) > SUMMARY_MAX_CHARS:
        summary = summary[:SUMMARY_MAX_CHARS - 1] + '…'
    return summary


def lookup_curation(curations: Dict[str, dict], name: str, url: str) -> Optional[dict]:
    repo = normalize_repo_url(url)
    keys = [k.strip().lower() for k in curations.keys()]
    candidates = []
    if repo:
        candidates.append(repo)
    candidates.append(normalize_dir_name(name))
    candidates.append(name.strip().lower())
    for candidate in candidates:
        if candidate in keys:
            for raw_key, value in curations.items():
                if raw_key.strip().lower() == candidate and isinstance(value, dict):
                    return value
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description='生成插件分类映射表')
    parser.add_argument('--custom-nodes', required=True, help='ComfyUI custom_nodes 目录')
    parser.add_argument('--registry', default=str(_SOURCE_CODE_ROOT / 'comfyui_api_nodes.json'), help='CNR 节点注册表 JSON')
    parser.add_argument('--config', default=str(_SOURCE_ROOT / 'resource' / 'config' / 'plugin_categories.json'), help='分类配置文件')
    parser.add_argument('--curations', default=str(_SCRIPT_DIR / 'plugin_category_curations.json'), help='人工修正表')
    parser.add_argument('--report', default='', help='输出分类报告 JSON 路径（可选）')
    parser.add_argument('--write', action='store_true', help='写回分类配置文件 mapping 段')
    args = parser.parse_args()

    custom_nodes = Path(args.custom_nodes)
    config_path = Path(args.config)
    if not custom_nodes.is_dir():
        print(f'custom_nodes 目录不存在: {custom_nodes}')
        return 1

    config = json.loads(config_path.read_text(encoding='utf-8'))
    curations = {}
    curations_path = Path(args.curations)
    if curations_path.exists():
        curations = json.loads(curations_path.read_text(encoding='utf-8'))

    # 使用“仅含 categories 的临时配置”让规则重新打分，避免受旧 mapping 影响
    with tempfile.TemporaryDirectory() as tmp:
        rules_only_path = Path(tmp) / 'rules_only.json'
        rules_only_path.write_text(json.dumps({
            'categories': config.get('categories', []),
            'mapping': {}
        }, ensure_ascii=False), encoding='utf-8')
        classifier = PluginClassifier(
            shipped_config_path=rules_only_path,
            user_config_path=Path(tmp) / 'no_user.json'
        )
        registry = load_registry_index(Path(args.registry))

        report = []
        new_entries: Dict[str, dict] = {}
        for entry in sorted(custom_nodes.iterdir()):
            if not entry.is_dir() or entry.name == '__pycache__':
                continue
            name = entry.name
            url = read_git_url(entry)
            repo = normalize_repo_url(url)
            reg_item = registry.get(repo) if repo else None
            description = (reg_item.get('description') or '').strip() if reg_item else ''
            has_readme = find_readme_file(entry) is not None

            result = classifier.classify(name, entry, url, description)
            category = result['category']
            tags = list(result['tags'])
            summary = normalize_summary(result.get('summary') or description)

            curated = lookup_curation(curations, name, url)
            source = result.get('source', '')
            if curated:
                category = curated.get('category') or category
                tags = curated.get('tags', tags)
                summary = normalize_summary(curated.get('summary', summary))
                source = 'curated'

            normalized = normalize_dir_name(name)
            if not normalized:
                continue
            record = {
                'category': category,
                'tags': tags[:4],
                'summary': summary,
            }
            report.append({
                'name': name,
                'repo': repo,
                'category': category,
                'tags': record['tags'],
                'summary': summary,
                'source': source,
                'matched_keywords': result.get('matched_keywords', []),
                'has_readme': has_readme,
                'registry_desc': description[:120],
                'readme_head': extract_summary_from_readme(entry, 120),
            })
            if repo:
                new_entries[repo] = record
            new_entries[normalized] = record

    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'报告已写入: {args.report}')

    # 控制台摘要
    from collections import Counter
    counts = Counter(item['category'] for item in report)
    print(f'共 {len(report)} 个插件；分类分布: {dict(counts)}')
    for item in report:
        flag = '' if item['category'] != 'uncategorized' else '  <-- 未分类'
        print(f"[{item['category']:14}] {item['name']}  ({item['source']}){flag}")

    if args.write:
        mapping = config.get('mapping', {})
        mapping.update(new_entries)
        # 清理旧 mapping 中已失效的目录键？保留手工条目，只覆盖新扫描到的键
        config['mapping'] = dict(sorted(mapping.items()))
        config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print(f'已写回: {config_path}（mapping 共 {len(config["mapping"])} 条）')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
