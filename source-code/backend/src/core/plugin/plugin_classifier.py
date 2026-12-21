"""
插件分类器

根据可扩展的分类规则与离线映射表，为插件推断分类、标签与简介。

数据来源（优先级从高到低）：
1. 用户覆盖：<用户数据根>/config/plugin_categories.user.json 的 overrides
2. 用户规则：同文件的 user_rules（names / urls / keywords 匹配）
3. 随包映射：resource/config/plugin_categories.json 的 mapping（按仓库 URL 或目录名索引）
4. 关键词打分：categories 中的 strong_keywords / keywords 对 名称+仓库+简介+README 打分
5. 兜底：uncategorized（未分类）

用户想新增分类规则时，只需编辑用户目录下的 plugin_categories.user.json（无需改动随包文件）：
{
  "categories": [
    {"id": "my_category", "name": "我的分类", "keywords": ["foo"], "tags": ["标签"]}
  ],
  "user_rules": [
    {"match": {"names": ["my-plugin", "other-*"], "urls": ["github.com/me/repo"], "keywords": ["foo"]},
     "category": "my_category", "tags": ["标签"], "summary": "一句话说明"}
  ],
  "overrides": {
    "plugin-dir-name": {"category": "audio", "tags": ["语音"], "summary": "..."}
  }
}
user_rules 的 match 内各字段为 AND 关系（都填则都需命中），字段内多个值为 OR；
names 支持通配符（fnmatch），urls 为子串匹配（忽略协议/大小写/.git），keywords 匹配名称+简介+README。
"""

import fnmatch
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


UNCATEGORIZED_ID = 'uncategorized'
UNCATEGORIZED_NAME = '未分类'
MIN_SCORE = 2.0
SUMMARY_MAX_CHARS = 160

_MARKUP_TAG_RE = re.compile(r'</?[A-Za-z][^>\n]{0,300}>')
# 摘要被截断后可能只剩半个标签（如 `<div align="center" 🚀 标题…`），只清理串首残留
_LEADING_TAG_RE = re.compile(
    r'^\s*</?[A-Za-z][A-Za-z0-9-]*'
    r'(?:\s+[A-Za-z_:][-A-Za-z0-9_:.]*(?:\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+))?)*\s*/?'
)
_HTML_ENTITIES = {
    '&nbsp;': ' ', '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'", '&apos;': "'",
}


def strip_markup(text: str) -> str:
    """去掉简介里的 HTML 标签与常见实体，避免前端直接显示 `<div align=...>` 这类源码"""
    if not text:
        return ''
    cleaned = _MARKUP_TAG_RE.sub(' ', str(text))
    cleaned = _LEADING_TAG_RE.sub(' ', cleaned)
    for entity, char in _HTML_ENTITIES.items():
        cleaned = cleaned.replace(entity, char)
    return cleaned


def normalize_repo_url(url: Optional[str]) -> str:
    """把 Git 仓库地址归一化为 host/owner/repo 小写形式（去协议、.git、末尾斜杠）"""
    if not url:
        return ''
    value = str(url).strip().lower().rstrip('/')
    value = re.sub(r'\.git$', '', value)
    value = re.sub(r'^https?://', '', value)
    value = re.sub(r'^git@([^:]+):', r'\1/', value)
    value = re.sub(r'^ssh://', '', value)
    return value


def normalize_dir_name(name: Optional[str]) -> str:
    """归一化插件目录名：小写并去掉 .disabled 后缀"""
    if not name:
        return ''
    value = str(name).strip().lower()
    if value.endswith('.disabled'):
        value = value[:-len('.disabled')]
    return value


def _keyword_matches(keyword: str, text: str) -> bool:
    """关键词匹配：纯 ASCII 词加边界避免 tts/llm 命中普通单词内部，其余按子串"""
    if not keyword:
        return False
    kw = keyword.lower().strip()
    if not kw:
        return False
    if re.fullmatch(r'[a-z0-9][a-z0-9 _\-]*', kw):
        pattern = r'(?<![a-z0-9])' + re.escape(kw) + r'(?![a-z0-9])'
        return re.search(pattern, text) is not None
    return kw in text


class PluginClassifier:
    """插件分类器（规则与映射变更后自动热加载，支持用户扩展）"""

    def __init__(
        self,
        shipped_config_path: Optional[Path] = None,
        user_config_path: Optional[Path] = None
    ):
        self._shipped_config_path = shipped_config_path
        self._user_config_path = user_config_path
        self._cache_key: Optional[Tuple] = None
        self._config: Dict[str, Any] = {'categories': [], 'categories_by_id': {}, 'mapping': {}, 'user_rules': [], 'user_overrides': {}}
        self._readme_cache: Dict[str, Tuple[float, str]] = {}

    # ---------- 路径与配置 ----------

    def _resolve_paths(self) -> Tuple[Path, Path]:
        if self._shipped_config_path is not None and self._user_config_path is not None:
            return self._shipped_config_path, self._user_config_path
        from backend.src.utils.paths import get_resource_config_dir, get_config_dir
        shipped = self._shipped_config_path or (get_resource_config_dir() / 'plugin_categories.json')
        user = self._user_config_path or (get_config_dir() / 'plugin_categories.user.json')
        return shipped, user

    @staticmethod
    def _read_json(path: Path) -> Dict[str, Any]:
        try:
            if not path.exists():
                return {}
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def _file_mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime if path.exists() else 0.0
        except OSError:
            return 0.0

    def _load_config(self) -> Dict[str, Any]:
        shipped_path, user_path = self._resolve_paths()
        cache_key = (str(shipped_path), self._file_mtime(shipped_path), str(user_path), self._file_mtime(user_path))
        if cache_key == self._cache_key and self._config['categories'] is not None:
            return self._config

        shipped = self._read_json(shipped_path)
        user = self._read_json(user_path)

        # 合并分类定义：随包 + 用户自定义（同 id 时用户覆盖）
        categories_by_id: Dict[str, Dict[str, Any]] = {}
        ordered_categories: List[str] = []
        for category in list(shipped.get('categories', [])) + list(user.get('categories', [])):
            if not isinstance(category, dict) or not category.get('id'):
                continue
            cid = str(category['id'])
            if cid not in categories_by_id:
                ordered_categories.append(cid)
            merged = dict(categories_by_id.get(cid, {}))
            merged.update(category)
            categories_by_id[cid] = merged

        mapping: Dict[str, Dict[str, Any]] = {}
        for source in (shipped.get('mapping', {}), shipped.get('overrides', {})):
            if isinstance(source, dict):
                mapping.update(source)

        user_overrides = user.get('overrides', {}) if isinstance(user.get('overrides'), dict) else {}
        user_rules = user.get('user_rules', []) if isinstance(user.get('user_rules'), list) else []

        self._config = {
            'categories': [categories_by_id[cid] for cid in ordered_categories],
            'categories_by_id': categories_by_id,
            'mapping': {str(k).strip().lower(): v for k, v in mapping.items() if isinstance(v, dict)},
            'user_rules': [r for r in user_rules if isinstance(r, dict)],
            'user_overrides': {str(k).strip().lower(): v for k, v in user_overrides.items() if isinstance(v, dict)},
        }
        self._cache_key = cache_key
        return self._config

    def reload(self) -> None:
        """强制清空配置缓存（下次分类时重新读取规则文件）"""
        self._cache_key = None

    # ---------- 结果构造 ----------

    def _category_name(self, category_id: str, fallback: str = '') -> str:
        if category_id == UNCATEGORIZED_ID:
            return UNCATEGORIZED_NAME
        category = self._config['categories_by_id'].get(category_id)
        if category and category.get('name'):
            return str(category['name'])
        return fallback or category_id

    def _make_result(
        self,
        category_id: str,
        tags: Optional[List[str]] = None,
        summary: str = '',
        source: str = 'rules',
        category_name: str = ''
    ) -> Dict[str, Any]:
        if not category_id:
            category_id = UNCATEGORIZED_ID
        clean_tags: List[str] = []
        for tag in (tags or []):
            tag_text = str(tag).strip()
            if tag_text and tag_text not in clean_tags:
                clean_tags.append(tag_text)
        summary_text = ' '.join(strip_markup(summary).split())
        if len(summary_text) > SUMMARY_MAX_CHARS:
            summary_text = summary_text[:SUMMARY_MAX_CHARS - 1] + '…'
        return {
            'category': category_id,
            'category_name': self._category_name(category_id, category_name),
            'tags': clean_tags[:6],
            'summary': summary_text,
            'source': source,
        }

    @staticmethod
    def _lookup_override(
        lowered_map: Dict[str, Any],
        plugin_name: str,
        git_url: str,
        source: str
    ) -> Optional[Dict[str, Any]]:
        """按 仓库URL → 目录名 的顺序在覆盖表中查找（覆盖表 key 已小写）"""
        repo = normalize_repo_url(git_url)
        name_key = normalize_dir_name(plugin_name)
        raw_name_key = plugin_name.strip().lower()
        candidates = []
        if repo:
            candidates.extend([repo, f'https://{repo}', f'https://{repo}.git'])
        if name_key:
            candidates.append(name_key)
            candidates.extend([f'{name_key}.disabled', f'{name_key}-disabled'])
        if raw_name_key and raw_name_key not in candidates:
            candidates.append(raw_name_key)

        for key in candidates:
            entry = lowered_map.get(key)
            if isinstance(entry, dict):
                return entry
        return None

    def _entry_from_dict(self, entry: Dict[str, Any], source: str) -> Dict[str, Any]:
        return self._make_result(
            str(entry.get('category') or ''),
            entry.get('tags') if isinstance(entry.get('tags'), list) else [],
            str(entry.get('summary') or ''),
            source,
            str(entry.get('category_name') or ''),
        )

    # ---------- 用户规则 ----------

    def _match_user_rules(
        self,
        plugin_name: str,
        git_url: str,
        description: str,
        readme_text: str
    ) -> Optional[Dict[str, Any]]:
        name_lower = plugin_name.strip().lower()
        name_clean = normalize_dir_name(plugin_name)
        repo = normalize_repo_url(git_url)
        haystack = f'{name_clean} {repo} {description} {readme_text}'.lower()

        for rule in self._config['user_rules']:
            match = rule.get('match') if isinstance(rule.get('match'), dict) else {}
            names = [str(v) for v in match.get('names', [])] if isinstance(match.get('names'), list) else []
            urls = [str(v) for v in match.get('urls', [])] if isinstance(match.get('urls'), list) else []
            keywords = [str(v) for v in match.get('keywords', [])] if isinstance(match.get('keywords'), list) else []

            if not names and not urls and not keywords:
                continue

            if names:
                hit = False
                for pattern in names:
                    p = pattern.strip().lower()
                    if fnmatch.fnmatch(name_lower, p) or fnmatch.fnmatch(name_clean, p):
                        hit = True
                        break
                if not hit:
                    continue

            if urls:
                hit = False
                for u in urls:
                    normalized = normalize_repo_url(u)
                    if normalized and (normalized in repo or (repo and repo in normalized)):
                        hit = True
                        break
                if not hit:
                    continue

            if keywords:
                if not all(_keyword_matches(kw, haystack) for kw in keywords if kw.strip()):
                    continue

            category_id = str(rule.get('category') or '')
            tags = rule.get('tags') if isinstance(rule.get('tags'), list) else []
            return self._make_result(
                category_id,
                tags,
                str(rule.get('summary') or ''),
                'user_rule',
                str(rule.get('category_name') or ''),
            )
        return None

    # ---------- 关键词打分 ----------

    def _score_categories(
        self,
        plugin_name: str,
        git_url: str,
        description: str,
        readme_text: str
    ) -> Optional[Dict[str, Any]]:
        name_text = f'{normalize_dir_name(plugin_name)} {normalize_repo_url(git_url)}'.lower()
        body_text = f'{description or ""} {readme_text or ""}'.lower()

        best_category: Optional[Dict[str, Any]] = None
        best_score = 0.0
        best_matched: List[str] = []

        for category in self._config['categories']:
            score = 0.0
            matched: List[str] = []

            for kw in category.get('strong_keywords', []) or []:
                kw_text = str(kw)
                if _keyword_matches(kw_text, name_text):
                    score += 6.0
                    matched.append(kw_text)
                elif _keyword_matches(kw_text, body_text):
                    score += 2.0

            for kw in category.get('keywords', []) or []:
                kw_text = str(kw)
                if _keyword_matches(kw_text, name_text):
                    score += 3.0
                    matched.append(kw_text)
                elif _keyword_matches(kw_text, body_text):
                    score += 1.0

            if score > best_score:
                best_score = score
                best_category = category
                best_matched = matched

        if not best_category or best_score < MIN_SCORE:
            return None

        tags = best_category.get('tags') if isinstance(best_category.get('tags'), list) else []
        result = self._make_result(
            str(best_category.get('id')),
            tags,
            '',
            'rules',
            str(best_category.get('name') or ''),
        )
        result['score'] = round(best_score, 1)
        result['matched_keywords'] = best_matched[:5]
        return result

    # ---------- 对外接口 ----------

    def _readme_snippet(self, plugin_path: Optional[Path]) -> str:
        if not plugin_path:
            return ''
        try:
            key = str(plugin_path)
            mtime = 0.0
            for candidate in ('README.zh-CN.md', 'README.md', 'readme.md'):
                p = plugin_path / candidate
                if p.exists():
                    mtime = p.stat().st_mtime
                    break
            cached = self._readme_cache.get(key)
            if cached and cached[0] == mtime:
                return cached[1]
            from .plugin_readme import extract_summary_from_readme
            snippet = extract_summary_from_readme(plugin_path)
            self._readme_cache[key] = (mtime, snippet)
            return snippet
        except Exception:
            return ''

    def classify(
        self,
        plugin_name: str,
        plugin_path: Optional[Path] = None,
        git_url: str = '',
        description: str = ''
    ) -> Dict[str, Any]:
        """
        对单个插件分类，返回 {category, category_name, tags, summary, source}
        """
        config = self._load_config()
        readme_text = self._readme_snippet(plugin_path)
        fallback_summary = ' '.join(str(description or '').split()) or readme_text

        # 1. 用户覆盖
        override_entry = self._lookup_override(config['user_overrides'], plugin_name, git_url, 'user_override')
        if override_entry:
            entry = dict(override_entry)
            if not entry.get('summary'):
                entry['summary'] = fallback_summary
            return self._entry_from_dict(entry, 'user_override')

        # 2. 用户规则
        rule_result = self._match_user_rules(plugin_name, git_url, description, readme_text)
        if rule_result:
            if not rule_result['summary']:
                rule_result['summary'] = self._make_result(rule_result['category'], [], fallback_summary)['summary']
            return rule_result

        # 3. 随包映射
        mapped_entry = self._lookup_override(config['mapping'], plugin_name, git_url, 'mapping')
        if mapped_entry:
            entry = dict(mapped_entry)
            if not entry.get('summary'):
                entry['summary'] = fallback_summary
            return self._entry_from_dict(entry, 'mapping')

        # 4. 关键词打分
        scored = self._score_categories(plugin_name, git_url, description, readme_text)
        if scored:
            scored['summary'] = self._make_result(scored['category'], [], fallback_summary)['summary']
            return scored

        # 5. 兜底：未分类也保留简介，便于前端搜索与展示
        return self._make_result(UNCATEGORIZED_ID, [], fallback_summary, 'none', UNCATEGORIZED_NAME)
