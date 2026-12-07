"""
测试隔离模式的写操作保护。

只读由部署环境决定：``test`` 环境恒只读；任意环境都可用 ``--test-mode`` 强制开启。
此时对**真实 ComfyUI 根**的写操作（插件安装/卸载、依赖安装、版本切换、
启动参数落盘等）必须显式拒绝，避免验证过程改动用户生产环境。

刻意不看 ``paths.is_test_mode()``：它表示"本次是隔离实例"，dev 用
``--user-data-dir`` 起沙箱时也为真，拿它做写保护会把开发环境一起锁死。
"""

from typing import Optional

TEST_MODE_WRITE_MESSAGE = (
    "[测试模式] 已拒绝写入真实 ComfyUI 根：{action}。"
    "测试实例只读，请改用测试用最小假 ComfyUI 目录验证。"
)


def guard_write(action: str) -> Optional[str]:
    """
    只读模式下返回错误文案，否则返回 None。

    调用方约定：``error = guard_write("安装插件"); if error: return {"success": False, "error": error}``
    """
    from backend.src.core import deploy_env

    if deploy_env.is_write_guard_enabled():
        return TEST_MODE_WRITE_MESSAGE.format(action=action)
    return None
