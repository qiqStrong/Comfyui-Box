"""
ProviderFactory 工厂类

负责根据配置创建对应的 AI Provider 实例。
使用工厂模式实现 Provider 的动态创建和注册。
"""

from typing import Dict, Any, Type
from .base_provider import BaseProvider
from .openai_provider import OpenAIProvider
from .spark_provider import SparkProvider
from .volcengine_provider import VolcengineProvider
from .zhipu_provider import ZhipuProvider
from .ollama_provider import OllamaProvider


class ProviderFactory:
    """AI Provider 工厂类
    
    负责创建和管理不同类型的 AI Provider 实例。
    支持动态注册新的 Provider 类型。
    """
    
    # Provider 注册表：provider_name -> Provider 类
    _providers: Dict[str, Type[BaseProvider]] = {
        'openai': OpenAIProvider,
        'deepseek': OpenAIProvider,      # DeepSeek 兼容 OpenAI API
        'dashscope': OpenAIProvider,     # 阿里云百炼（通义千问）OpenAI 兼容模式
        'siliconflow': OpenAIProvider,   # 硅基流动 兼容 OpenAI API
        'agnes': OpenAIProvider,         # Agnes AI 国内节点，兼容 OpenAI API
        'agnes-intl': OpenAIProvider,    # Agnes AI 国际节点，兼容 OpenAI API
        'openrouter': OpenAIProvider,    # OpenRouter 兼容 OpenAI API
        'lmstudio': OpenAIProvider,      # LM Studio 本地服务兼容 OpenAI API
        'xflow': OpenAIProvider,         # 兼容旧配置：XFlow
        'iflow': OpenAIProvider,         # 兼容旧配置：iFlow
        'custom-openai': OpenAIProvider,  # 通用 OpenAI API
        'spark': SparkProvider,
        'volcengine': VolcengineProvider,
        'zhipu': ZhipuProvider,
        'ollama': OllamaProvider,
    }
    
    # Provider 默认 Base URL 配置
    _default_base_urls: Dict[str, str] = {
        'openai': 'https://api.openai.com/v1',
        'deepseek': 'https://api.deepseek.com',
        'dashscope': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        'siliconflow': 'https://api.siliconflow.cn/v1',
        'agnes': 'https://apihub.agnes-ai.cn/v1',  # 中国大陆用户使用国内节点
        'agnes-intl': 'https://apihub.agnes-ai.com/v1',  # 国际节点
        'openrouter': 'https://openrouter.ai/api/v1',
        'lmstudio': 'http://127.0.0.1:1234/v1',
        'xflow': 'https://api.xflow.cc/v1',
        'iflow': 'https://apis.iflow.cn/v1',
        'volcengine': 'https://ark.cn-beijing.volces.com/api/v3',
        'zhipu': 'https://open.bigmodel.cn/api/paas/v4',
        'ollama': 'http://localhost:11434',
    }
    
    @classmethod
    def create(cls, provider_name: str, config: Dict[str, Any], use_proxy: bool = False) -> BaseProvider:
        """创建 Provider 实例
        
        Args:
            provider_name: Provider 名称（openai/spark/volcengine/zhipu/ollama）
            config: Provider 配置字典
                {
                    "api_key": str,
                    "base_url": str,  # 可选
                    "model": str,
                    "temperature": float,
                    "max_tokens": int,
                    ...
                }
            use_proxy: 是否使用系统代理（默认 False）
        
        Returns:
            BaseProvider: Provider 实例
        
        Raises:
            ValueError: 当 provider_name 不存在时抛出
        
        Example:
            config = {
                "api_key": "sk-xxx",
                "model": "gpt-4o",
                "temperature": 0.7
            }
            provider = ProviderFactory.create("openai", config, use_proxy=True)
        """
        # 检查 provider_name 是否有效
        if provider_name not in cls._providers:
            available = ', '.join(cls._providers.keys())
            raise ValueError(
                f"未知的 Provider: '{provider_name}'. "
                f"可用的 Provider: {available}"
            )
        
        # 复制配置，避免修改原始配置
        config = config.copy()
        
        # 如果 base_url 为空且该 provider 有默认 URL，则设置默认值
        if not config.get('base_url') and provider_name in cls._default_base_urls:
            config['base_url'] = cls._default_base_urls[provider_name]

        # LM Studio 本地服务无需 API Key，但 OpenAIProvider 要求非空，给个占位值即可
        if provider_name == 'lmstudio' and not config.get('api_key'):
            config['api_key'] = 'lm-studio'
        
        # 获取 Provider 类
        provider_class = cls._providers[provider_name]
        
        # 创建并返回实例（传递 use_proxy 参数）
        return provider_class(config, use_proxy=use_proxy)
    
    @classmethod
    def register(cls, provider_name: str, provider_class: Type[BaseProvider]) -> None:
        """注册新的 Provider 类型
        
        Args:
            provider_name: Provider 名称
            provider_class: Provider 类（必须继承自 BaseProvider）
        
        Raises:
            TypeError: 当 provider_class 不是 BaseProvider 的子类时抛出
        
        Example:
            class CustomProvider(BaseProvider):
                ...
            
            ProviderFactory.register("custom", CustomProvider)
        """
        # 验证 provider_class 是 BaseProvider 的子类
        if not issubclass(provider_class, BaseProvider):
            raise TypeError(
                f"Provider 类必须继承自 BaseProvider, "
                f"但得到: {provider_class.__name__}"
            )
        
        # 注册到注册表
        cls._providers[provider_name] = provider_class
    
    @classmethod
    def get_available_providers(cls) -> list[str]:
        """获取所有已注册的 Provider 名称列表
        
        Returns:
            Provider 名称列表
        
        Example:
            providers = ProviderFactory.get_available_providers()
            # ['openai', 'spark', 'volcengine', ...]
        """
        return list(cls._providers.keys())
    
    @classmethod
    def is_provider_available(cls, provider_name: str) -> bool:
        """检查指定的 Provider 是否可用
        
        Args:
            provider_name: Provider 名称
        
        Returns:
            是否可用
        
        Example:
            if ProviderFactory.is_provider_available("openai"):
                provider = ProviderFactory.create("openai", config)
        """
        return provider_name in cls._providers
