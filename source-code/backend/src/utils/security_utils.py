"""
安全工具模块
用于敏感信息脱敏、安全日志等
"""

import re
from typing import Any, Dict, List


# 敏感字段列表（需要完全掩码）
SENSITIVE_KEYS = {
    'apiToken',      # GitHub API Token
    'api_token',
    'token',
    'password',
    'passwd',
    'secret',
    'api_key',
    'apiKey',
    'access_token',
    'accessToken',
    'private_key',
    'privateKey',
}

# 半敏感字段（保留首尾）
SEMI_SENSITIVE_KEYS = {
    'host',          # 代理主机
    'customProxyUrl',
    'customMirrors',
}


def mask_api_key(api_key: str) -> str:
    """
    掩码 API Key（保留前3后4）

    Args:
        api_key: 原始 API Key

    Returns:
        掩码后的 API Key

    Example:
        >>> mask_api_key("github_pat_11AHJXXXXXX")
        "git******jEN"
    """
    if not api_key or not isinstance(api_key, str):
        return ""

    if len(api_key) <= 7:
        return "***"

    return f"{api_key[:3]}{'*' * (len(api_key) - 7)}{api_key[-4:]}"


def mask_sensitive_value(key: str, value: Any) -> Any:
    """
    根据 key 名称判断并掩码敏感值

    Args:
        key: 配置项键名
        value: 配置项值

    Returns:
        掩码后的值或原值
    """
    if not isinstance(value, str):
        return value

    # 完全敏感字段：替换为固定掩码
    if key in SENSITIVE_KEYS:
        if not value:
            return ""
        return "********" if len(value) > 8 else "*" * len(value)

    # 半敏感字段：保留前3后4
    if key in SEMI_SENSITIVE_KEYS:
        if not value:
            return value
        return mask_api_key(value)

    return value


def mask_dict_recursive(data: Any, parent_key: str = "") -> Any:
    """
    递归掩码字典中的敏感信息

    Args:
        data: 要处理的数据（dict / list / 基本类型）
        parent_key: 父级键名（用于嵌套判断）

    Returns:
        掩码后的数据副本
    """
    if isinstance(data, dict):
        masked = {}
        for key, value in data.items():
            # 递归处理子项
            masked[key] = mask_dict_recursive(value, key)
        return masked

    elif isinstance(data, list):
        return [mask_dict_recursive(item, parent_key) for item in data]

    elif isinstance(data, str) and parent_key:
        # 对字符串值应用掩码规则
        return mask_sensitive_value(parent_key, data)

    else:
        return data


def sanitize_for_log(config: Dict) -> Dict:
    """
    为日志输出清理配置对象（深拷贝 + 递归掩码）

    Args:
        config: 原始配置字典

    Returns:
        掩码后的配置副本（原对象不变）

    Example:
        >>> cfg = {"github": {"apiToken": "secret123"}, "language": {"current": "zh-CN"}}
        >>> sanitize_for_log(cfg)
        {"github": {"apiToken": "********"}, "language": {"current": "zh-CN"}}
    """
    import copy
    # 深拷贝避免修改原对象
    safe_config = copy.deepcopy(config)
    return mask_dict_recursive(safe_config)
