"""插件分类器与 README 读取单元测试"""

import json
from pathlib import Path

import pytest

from backend.src.core.plugin.plugin_classifier import (
    PluginClassifier,
    normalize_dir_name,
    normalize_repo_url,
    strip_markup,
)
from backend.src.core.plugin.plugin_readme import (
    MAX_README_BYTES,
    extract_summary_from_readme,
    find_readme_file,
    find_readme_info,
    read_plugin_readme,
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def _make_config(tmp_path: Path, mapping=None, categories=None) -> Path:
    config = {
        'categories': categories or [
            {'id': 'video', 'name': '视频', 'strong_keywords': ['video', 'wanvideo'], 'keywords': ['h3'], 'tags': ['视频']},
            {'id': 'audio', 'name': '音频', 'strong_keywords': ['tts'], 'keywords': ['audio'], 'tags': ['音频']},
            {'id': 'image_edit', 'name': '图像编辑', 'strong_keywords': ['inpaint'], 'keywords': ['mask'], 'tags': ['编辑']},
        ],
        'mapping': mapping or {},
    }
    path = tmp_path / 'plugin_categories.json'
    path.write_text(json.dumps(config, ensure_ascii=False), encoding='utf-8')
    return path


def _classifier(tmp_path: Path, mapping=None) -> PluginClassifier:
    return PluginClassifier(
        shipped_config_path=_make_config(tmp_path, mapping),
        user_config_path=tmp_path / 'plugin_categories.user.json',
    )


def test_normalize_helpers():
    assert normalize_repo_url('https://github.com/Owner/Repo.git/') == 'github.com/owner/repo'
    assert normalize_repo_url('git@github.com:Owner/Repo.git') == 'github.com/owner/repo'
    assert normalize_repo_url('') == ''
    assert normalize_dir_name('My-Plugin.disabled') == 'my-plugin'
    assert normalize_dir_name(None) == ''


def test_mapping_by_dir_name_and_disabled_suffix(tmp_path):
    classifier = _classifier(tmp_path, mapping={
        'my-plugin': {'category': 'video', 'tags': ['视频'], 'summary': '映射简介'}
    })
    result = classifier.classify('My-Plugin.disabled')
    assert result['category'] == 'video'
    assert result['category_name'] == '视频'
    assert result['summary'] == '映射简介'
    assert result['source'] == 'mapping'


def test_mapping_by_repo_url_priority(tmp_path):
    classifier = _classifier(tmp_path, mapping={
        'github.com/owner/repo': {'category': 'audio', 'tags': ['音频'], 'summary': 'URL 命中'}
    })
    result = classifier.classify('whatever-dir', git_url='https://github.com/Owner/Repo.git')
    assert result['category'] == 'audio'
    assert result['source'] == 'mapping'


def test_mapping_without_summary_falls_back_to_description(tmp_path):
    plugin_dir = tmp_path / 'plug'
    _write(plugin_dir / 'README.md', '# Title\n\n这个插件用于视频生成。')
    classifier = _classifier(tmp_path, mapping={'plug': {'category': 'video'}})
    result = classifier.classify('plug', plugin_dir, description='来自注册表的描述')
    assert result['summary'] == '来自注册表的描述'


def test_rules_scoring_name_and_readme(tmp_path):
    plugin_dir = tmp_path / 'plug'
    _write(plugin_dir / 'README.md', '# Demo\n\nBatch inpaint helper for ComfyUI.')
    classifier = _classifier(tmp_path)
    result = classifier.classify('demo-nodes', plugin_dir)
    assert result['category'] == 'image_edit'
    assert result['source'] == 'rules'
    assert 'inpaint' in result['summary'].lower()


def test_uncategorized_keeps_summary_from_readme(tmp_path):
    plugin_dir = tmp_path / 'mystery'
    _write(plugin_dir / 'README.md', '# Mystery\n\nA tiny helper with no strong signal.')
    classifier = _classifier(tmp_path)
    result = classifier.classify('mystery', plugin_dir)
    assert result['category'] == 'uncategorized'
    assert result['category_name'] == '未分类'
    assert 'tiny helper' in result['summary']


def test_user_rules_hot_reload_and_precedence(tmp_path):
    plugin_dir = tmp_path / 'plug'
    _write(plugin_dir / 'README.md', '# Plug\n\nvideo tool')
    classifier = _classifier(tmp_path, mapping={'plug': {'category': 'video', 'summary': '映射'}})
    assert classifier.classify('plug', plugin_dir)['source'] == 'mapping'

    user_config = tmp_path / 'plugin_categories.user.json'
    user_config.write_text(json.dumps({
        'categories': [{'id': 'my_cat', 'name': '我的分类', 'keywords': ['mytoken']}],
        'user_rules': [
            {'match': {'names': ['my-*'], 'keywords': ['mytoken']}, 'category': 'my_cat', 'tags': ['自定义'], 'summary': '规则命中'}
        ],
        'overrides': {'plug': {'category': 'audio', 'summary': '用户覆盖'}},
    }, ensure_ascii=False), encoding='utf-8')

    # 覆盖优先级最高
    overridden = classifier.classify('plug', plugin_dir)
    assert overridden['category'] == 'audio'
    assert overridden['source'] == 'user_override'
    assert overridden['summary'] == '用户覆盖'

    # 用户规则：名称通配 + 关键词同时命中
    other_dir = tmp_path / 'my-tool'
    _write(other_dir / 'README.md', '# My Tool\n\ncontains MyToken inside')
    ruled = classifier.classify('my-tool', other_dir)
    assert ruled['category'] == 'my_cat'
    assert ruled['category_name'] == '我的分类'
    assert ruled['source'] == 'user_rule'
    assert ruled['summary'] == '规则命中'

    # 关键词不满足则不命中规则
    assert classifier.classify('my-other', tmp_path)['source'] != 'user_rule'
    # 热更新：删除用户配置后恢复映射
    user_config.unlink()
    assert classifier.classify('plug', plugin_dir)['source'] == 'mapping'


def test_user_rule_url_match(tmp_path):
    classifier = _classifier(tmp_path)
    user_config = tmp_path / 'plugin_categories.user.json'
    user_config.write_text(json.dumps({
        'user_rules': [{'match': {'urls': ['github.com/me/plug']}, 'category': 'video'}]
    }), encoding='utf-8')
    result = classifier.classify('renamed', git_url='https://github.com/Me/Plug.git')
    assert result['category'] == 'video'
    assert result['source'] == 'user_rule'


def test_readme_language_priority_and_encoding(tmp_path):
    plugin_dir = tmp_path / 'p'
    _write(plugin_dir / 'README.md', 'English readme')
    assert find_readme_file(plugin_dir, 'zh').name == 'README.md'
    _write(plugin_dir / 'README.zh-CN.md', '中文说明')
    assert find_readme_file(plugin_dir, 'zh').name == 'README.zh-CN.md'
    assert find_readme_file(plugin_dir, 'en').name == 'README.md'
    assert find_readme_info(plugin_dir, 'en') == (True, 'README.md')
    assert find_readme_file(tmp_path / 'missing') is None

    # GBK 编码回退
    gbk_dir = tmp_path / 'gbk'
    gbk_dir.mkdir()
    (gbk_dir / 'README.md').write_bytes('中文GBK编码说明'.encode('gb18030'))
    readme = read_plugin_readme(gbk_dir)
    assert '中文GBK编码说明' in readme['content']


def test_readme_truncation_and_summary(tmp_path):
    plugin_dir = tmp_path / 'big'
    _write(plugin_dir / 'README.md', 'A' * (MAX_README_BYTES + 100))
    readme = read_plugin_readme(plugin_dir)
    assert readme['truncated'] is True
    assert '已截断显示' in readme['content']

    summary_dir = tmp_path / 'summary'
    _write(summary_dir / 'README.md', '# Title\n\n> quote\n\n```python\nprint(1)\n```\n\n实际说明文字')
    summary = extract_summary_from_readme(summary_dir, 200)
    assert '实际说明文字' in summary
    assert 'print' not in summary


@pytest.mark.parametrize('language', ['zh', 'en', 'ja'])
def test_readme_lookup_never_escapes_plugin_dir(tmp_path, language):
    outside = tmp_path / 'README.md'
    _write(outside, 'outside')
    plugin_dir = tmp_path / 'p'
    plugin_dir.mkdir()
    assert find_readme_file(plugin_dir, language) is None


def test_summary_strips_html_markup(tmp_path):
    classifier = PluginClassifier(_make_config(tmp_path))
    plugin_dir = tmp_path / 'Anomalous_Model_Browser'
    _write(plugin_dir / 'README.md', '# Title\n<div align="center">🐍 <b>Model Browser</b> &nbsp; 简介</div>')

    result = classifier.classify('Anomalous_Model_Browser', plugin_dir, '')

    assert '<div' not in result['summary']
    assert '<b>' not in result['summary']
    assert 'Model Browser' in result['summary']
    assert '&nbsp;' not in result['summary']
    assert '<div' not in extract_summary_from_readme(plugin_dir)


def test_strip_markup_handles_truncated_tag_prefix():
    # 旧映射表里摘要被截断，可能只剩半个标签
    assert strip_markup('<div align="center" 🚀 标题') == ' 🚀 标题'
    assert 'a < b' in strip_markup('a < b 的数学表达')


def test_strip_markup_handles_truncated_tag_prefix():
    # 旧映射表里摘要被截断，可能只剩半个标签
    assert strip_markup('<div align="center" 🚀 标题') == ' 🚀 标题'
    assert 'a < b' in strip_markup('a < b 的数学表达')
