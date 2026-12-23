"""插件管理共享锁

pip 安装（安装流程、更新后依赖安装、手动安装依赖）必须全局串行，
避免多个子进程同时写同一个 Python 环境的 site-packages。
"""

import threading

# 进程内全局 pip 安装锁（可重入：任务内部如再调用依赖安装时不会自锁）
PIP_INSTALL_LOCK = threading.RLock()
