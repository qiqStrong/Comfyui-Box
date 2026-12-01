"""
测试 security_utils 模块的敏感信息脱敏功能
"""

import pytest
from backend.src.utils.security_utils import (
    mask_api_key,
    sanitize_for_log,
    mask_dict_recursive,
)


class TestMaskApiKey:
    """测试 API Key 掩码函数"""

    def test_mask_github_token(self):
        """测试 GitHub Token 掩码"""
        token = "gitfaketoken1234567890ojEN"
        masked = mask_api_key(token)
        assert masked.startswith("git")
        assert masked.endswith("ojEN")
        assert "******" in masked
        # 掩码后长度不变（前3+星号+后4）
        assert len(masked) == len(token)

    def test_mask_short_key(self):
        """测试短密钥"""
        assert mask_api_key("abc") == "***"
        assert mask_api_key("abc123") == "***"

    def test_mask_empty(self):
        """测试空值"""
        assert mask_api_key("") == ""
        assert mask_api_key(None) == ""

    def test_mask_non_string(self):
        """测试非字符串输入"""
        assert mask_api_key(12345) == ""
        assert mask_api_key([]) == ""


class TestSanitizeForLog:
    """测试配置对象脱敏函数"""

    def test_sanitize_github_config(self):
        """测试 GitHub 配置脱敏"""
        config = {
            "github": {
                "apiToken": "github_pat_SECRET123456789",
                "enabled": True
            },
            "language": {
                "current": "zh-CN"
            }
        }

        safe = sanitize_for_log(config)

        # 敏感字段被掩码
        assert safe["github"]["apiToken"] == "********"
        # 非敏感字段保留
        assert safe["github"]["enabled"] is True
        assert safe["language"]["current"] == "zh-CN"

    def test_sanitize_ai_config(self):
        """测试 AI 配置脱敏"""
        config = {
            "api_configs": [
                {
                    "id": "config-123",
                    "provider": "openai",
                    "api_key": "sk-proj-SECRETKEY123456789",
                    "model": "gpt-4"
                }
            ]
        }

        safe = sanitize_for_log(config)

        assert safe["api_configs"][0]["api_key"] == "********"
        assert safe["api_configs"][0]["provider"] == "openai"

    def test_sanitize_nested_secrets(self):
        """测试嵌套结构中的敏感字段"""
        config = {
            "level1": {
                "level2": {
                    "level3": {
                        "password": "secret123",
                        "token": "abc123def456"
                    }
                }
            }
        }

        safe = sanitize_for_log(config)

        assert safe["level1"]["level2"]["level3"]["password"] == "********"
        assert safe["level1"]["level2"]["level3"]["token"] == "********"

    def test_sanitize_list_of_dicts(self):
        """测试字典列表"""
        config = {
            "users": [
                {"name": "user1", "password": "pass1"},
                {"name": "user2", "password": "pass2"}
            ]
        }

        safe = sanitize_for_log(config)

        # password 长度 5，掩码应该是 5 个星号
        assert safe["users"][0]["password"] == "*****"
        assert safe["users"][1]["password"] == "*****"
        assert safe["users"][0]["name"] == "user1"

    def test_original_not_modified(self):
        """测试原对象不被修改（深拷贝）"""
        original = {
            "github": {
                "apiToken": "secret123"
            }
        }

        safe = sanitize_for_log(original)

        # 原对象未被修改
        assert original["github"]["apiToken"] == "secret123"
        # 返回的副本已脱敏
        assert safe["github"]["apiToken"] == "********"

    def test_empty_config(self):
        """测试空配置"""
        assert sanitize_for_log({}) == {}
        assert sanitize_for_log({"key": {}}) == {"key": {}}

    def test_non_sensitive_config(self):
        """测试无敏感信息的配置"""
        config = {
            "appearance": {
                "theme": "dark",
                "windowSize": "1680x1080"
            },
            "language": {
                "current": "zh-CN"
            }
        }

        safe = sanitize_for_log(config)

        # 完全相同（无需掩码）
        assert safe == config


class TestMaskDictRecursive:
    """测试递归掩码函数"""

    def test_mask_all_sensitive_keys(self):
        """测试所有敏感键名"""
        sensitive_keys = [
            "apiToken", "api_token", "token",
            "password", "passwd",
            "secret",
            "api_key", "apiKey",
            "access_token", "accessToken",
            "private_key", "privateKey"
        ]

        config = {key: "sensitive_value_123" for key in sensitive_keys}
        safe = mask_dict_recursive(config)

        for key in sensitive_keys:
            assert safe[key] == "********", f"Key '{key}' not masked"

    def test_preserve_non_string_values(self):
        """测试保留非字符串值"""
        config = {
            "api_key": "secret123",  # 应该被掩码
            "port": 8080,            # 应该保留
            "enabled": True,         # 应该保留
            "ratio": 0.5,            # 应该保留
            "items": [1, 2, 3]       # 应该保留
        }

        safe = mask_dict_recursive(config)

        assert safe["api_key"] == "********"
        assert safe["port"] == 8080
        assert safe["enabled"] is True
        assert safe["ratio"] == 0.5
        assert safe["items"] == [1, 2, 3]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
