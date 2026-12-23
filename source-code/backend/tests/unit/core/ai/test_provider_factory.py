"""ProviderFactory 服务商注册表测试

覆盖新增的常见服务商默认 Base URL、以及本地模型免 API Key 的行为。
"""

import pytest

from backend.src.core.ai.providers.factory import ProviderFactory
from backend.src.core.ai.providers.ollama_provider import OllamaProvider
from backend.src.core.ai.providers.openai_provider import OpenAIProvider


EXPECTED_BASE_URLS = {
    "deepseek": "https://api.deepseek.com",
    "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "siliconflow": "https://api.siliconflow.cn/v1",
    "agnes": "https://apihub.agnes-ai.cn/v1",
    "agnes-intl": "https://apihub.agnes-ai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "lmstudio": "http://127.0.0.1:1234/v1",
}


@pytest.mark.parametrize("provider,base_url", list(EXPECTED_BASE_URLS.items()))
def test_new_provider_default_base_url(provider, base_url):
    instance = ProviderFactory.create(provider, {"model": "demo", "api_key": "sk-test"})
    assert isinstance(instance, OpenAIProvider)
    assert instance.base_url == base_url


def test_lmstudio_without_api_key():
    """LM Studio 本地服务无需填写 API Key，工厂补占位值以通过 OpenAIProvider 校验。"""
    instance = ProviderFactory.create("lmstudio", {"model": "local-model"})
    assert isinstance(instance, OpenAIProvider)
    assert instance.base_url == "http://127.0.0.1:1234/v1"
    assert instance.config["api_key"]


def test_ollama_uses_ollama_provider_and_keeps_custom_base_url():
    instance = ProviderFactory.create("ollama", {"model": "qwen2", "base_url": "http://192.168.1.9:11434"})
    assert isinstance(instance, OllamaProvider)
    assert instance.base_url == "http://192.168.1.9:11434"


def test_legacy_providers_still_registered():
    """旧配置里可能仍存 xflow / iflow，工厂需保持兼容。"""
    for provider in ("xflow", "iflow", "zhipu", "volcengine", "custom-openai", "openai"):
        assert ProviderFactory.is_provider_available(provider)
