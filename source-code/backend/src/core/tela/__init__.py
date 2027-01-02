"""
Tela 推理引擎集成核心模块。

tela（sfumato-ai/tela）是独立的 C++20/CUDA 单二进制引擎，Box 只通过配置、
CLI 与 HTTP 与它交互；本包不修改 tela 本体。
"""

from .config_manager import TelaConfigManager

__all__ = ["TelaConfigManager"]
