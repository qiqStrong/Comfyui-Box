"""
插件 README 查找与读取

统一处理多语言 README 文件名匹配（大小写不敏感）、编码回退与大小截断。
仅读取插件根目录下的 README 文本文件，不跟随子目录或符号链接。
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 单次返回内容的最大字节数，避免超大 README 阻塞桥接层与前端渲染
MAX_README_BYTES = 256 * 1024

# 语言 -> 优先匹配的文件名（小写，按优先级排列）
_PRIORITY_BY_LANG: Dict[str, List[str]] = {
    'zh': [
        'readme.zh-cn.md', 'readme.zh_cn.md', 'readme_zh-cn.md', 'readme_zh_cn.md',
        'readme.zh.md', 'readme_zh.md', 'readme.cn.md', 'readme_cn.md',
        'readme-chinese.md', 'readme.chinese.md',
        'readme.md', 'readme.markdown', 'readme.txt',
    ],
    'en': [
        'readme.en.md', 'readme.en-us.md', 'readme_en.md', 'readme_en-us.md',
        'readme.md', 'readme.markdown', 'readme.txt',
    ],
}

# 非中英文时的通用顺序（先默认 README，再英文，再中文）
_PRIORITY_DEFAULT: List[str] = [
    'readme.md', 'readme.markdown', 'readme.txt',
    'readme.en.md', 'readme.en-us.md', 'readme_en.md', 'readme_en-us.md',
    'readme.zh-cn.md', 'readme.zh_cn.md', 'readme_zh-cn.md', 'readme_zh_cn.md',
    'readme.zh.md', 'readme_zh.md', 'readme.cn.md', 'readme_cn.md',
]

# 无扩展名的 README 也允许（极少数插件）
_ALLOWED_EXTS = {'.md', '.markdown', '.txt', ''}


def normalize_language(language: Optional[str]) -> str:
    """把语言标识归一化为 zh / en / other"""
    if not language:
        return 'zh'
    lang = str(language).strip().lower().replace('_', '-')
    if lang.startswith('zh'):
        return 'zh'
    if lang.startswith('en'):
        return 'en'
    return 'other'


def _is_readme_candidate(file_path: Path) -> bool:
    """判断是否为插件根目录下可用的 README 文本文件"""
    name = file_path.name.lower()
    if not name.startswith('readme'):
        return False
    if file_path.suffix.lower() not in _ALLOWED_EXTS:
        return False
    try:
        # 排除目录与链接，防止越界读取
        return file_path.is_file() and not file_path.is_symlink()
    except OSError:
        return False


def find_readme_file(plugin_path: Path, language: Optional[str] = 'zh') -> Optional[Path]:
    """
    在插件根目录查找最合适的 README 文件

    Args:
        plugin_path: 插件目录
        language: 界面语言（zh / en / 其它）

    Returns:
        匹配到的 README 文件路径；没有则返回 None
    """
    try:
        if not plugin_path or not plugin_path.is_dir():
            return None
        candidates: Dict[str, Path] = {}
        for entry in plugin_path.iterdir():
            if _is_readme_candidate(entry):
                candidates[entry.name.lower()] = entry
        if not candidates:
            return None
    except OSError:
        return None

    lang = normalize_language(language)
    priority = _PRIORITY_BY_LANG.get(lang, _PRIORITY_DEFAULT)
    for filename in priority:
        if filename in candidates:
            return candidates[filename]

    # 兜底：按文件名排序返回第一个 README（如 README.ja.md、README.fr.md 等）
    for key in sorted(candidates.keys()):
        return candidates[key]
    return None


def find_readme_info(plugin_path: Path, language: Optional[str] = 'zh') -> Tuple[bool, str]:
    """返回 (是否存在 README, 文件名)"""
    readme_path = find_readme_file(plugin_path, language)
    if not readme_path:
        return False, ''
    return True, readme_path.name


def read_readme_text(readme_path: Path, max_bytes: int = MAX_README_BYTES) -> Dict:
    """
    读取 README 文本（带编码回退与大小截断）

    Returns:
        {'content': str, 'size': int, 'truncated': bool}
    """
    size = readme_path.stat().st_size
    with open(readme_path, 'rb') as f:
        raw = f.read(max_bytes)
    truncated = size > max_bytes

    text: str
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        try:
            # 中文老项目常见的 GBK 编码
            text = raw.decode('gb18030')
        except UnicodeDecodeError:
            text = raw.decode('utf-8-sig', errors='replace')

    if truncated:
        text += '\n\n---\n\n> 文档内容过长，已截断显示（完整文件约 {} KB）。点击右上角“打开文件夹”查看原文。'.format(
            max(1, size // 1024)
        )

    return {'content': text, 'size': size, 'truncated': truncated}


def read_plugin_readme(plugin_path: Path, language: Optional[str] = 'zh') -> Optional[Dict]:
    """读取插件 README，返回 {filename, content, size, truncated}；不存在返回 None"""
    readme_path = find_readme_file(plugin_path, language)
    if not readme_path:
        return None
    info = read_readme_text(readme_path)
    info['filename'] = readme_path.name
    return info


def extract_summary_from_readme(plugin_path: Path, max_chars: int = 280) -> str:
    """
    抽取 README 开头用于分类打分的文本片段（去代码块、标题符号，限制长度）
    """
    readme_path = find_readme_file(plugin_path, 'zh')
    if not readme_path:
        return ''
    try:
        with open(readme_path, 'rb') as f:
            raw = f.read(4096)
    except OSError:
        return ''

    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        try:
            text = raw.decode('gb18030')
        except UnicodeDecodeError:
            text = raw.decode('utf-8-sig', errors='replace')

    # 去掉围栏代码块、HTML 标签与 markdown 符号，保留标题与正文词句
    import re
    text = re.sub(r'```.*?```', ' ', text, flags=re.S)
    text = re.sub(r'</?[A-Za-z][^>\n]{0,300}>', ' ', text)
    text = re.sub(r'[#>*_`\[\]()!-]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:max_chars]
