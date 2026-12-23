"""异步安装兼容入口

异步安装逻辑已迁移到 install_task_pool.py（线程池 + FIFO 队列），
本模块保留旧的导入路径，避免外部调用方失效。
"""

from .install_task_pool import (
    DEFAULT_MAX_WORKERS,
    InstallTaskPool,
    extract_plugin_name,
    install_plugin_async,
)

__all__ = [
    'DEFAULT_MAX_WORKERS',
    'InstallTaskPool',
    'extract_plugin_name',
    'install_plugin_async',
]
