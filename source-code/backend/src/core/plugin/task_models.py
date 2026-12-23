"""插件管理统一任务模型

供安装、更新、版本/分支切换、卸载、启用禁用、依赖安装共用。
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional


class InstallStage(str, Enum):
    """任务阶段枚举（保留 InstallStage 名称以兼容旧代码与前端类型）"""

    # 安装
    CLONING = "cloning"
    CHECKING_DEPS = "checking_deps"
    INSTALLING_DEPS = "installing_deps"
    # 更新 / 切换 / 卸载 / 启停 / 依赖
    PREPARING = "preparing"
    UPDATING = "updating"
    SWITCHING = "switching"
    UNINSTALLING = "uninstalling"
    TOGGLING = "toggling"
    INSTALLING_DEPENDENCY = "installing_dependency"
    # 终态
    SUCCESS = "success"
    FAILED = "failed"


class InstallStatus(str, Enum):
    """任务状态枚举"""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"


class PluginOperation(str, Enum):
    """统一插件操作类型"""

    INSTALL = "install"
    UPDATE = "update"
    SWITCH_BRANCH = "switch_branch"
    SWITCH_VERSION = "switch_version"
    UNINSTALL = "uninstall"
    TOGGLE = "toggle"
    INSTALL_DEPENDENCY = "install_dependency"
    SET_REMOTE = "set_remote"


OPERATION_LABELS: Dict[str, str] = {
    PluginOperation.INSTALL.value: "安装",
    PluginOperation.UPDATE.value: "更新",
    PluginOperation.SWITCH_BRANCH.value: "切换分支",
    PluginOperation.SWITCH_VERSION.value: "切换版本",
    PluginOperation.UNINSTALL.value: "卸载",
    PluginOperation.TOGGLE.value: "启用/禁用",
    PluginOperation.INSTALL_DEPENDENCY.value: "安装依赖",
    PluginOperation.SET_REMOTE.value: "设置远端",
}


def get_operation_label(operation: Any) -> str:
    """获取操作的中文标签，用于错误与提示文案。"""
    value = operation.value if isinstance(operation, Enum) else str(operation or "")
    return OPERATION_LABELS.get(value, "操作")


def _stage_value(stage: Any) -> str:
    if isinstance(stage, Enum):
        return str(stage.value)
    return str(stage or "")


@dataclass
class InstallTask:
    """兼容旧名称的统一插件任务信息。"""

    task_id: str
    plugin_name: str
    github_url: str
    stage: Any
    progress: float
    current_package: str = ""
    status: InstallStatus = InstallStatus.PENDING
    error_message: str = ""
    log_path: str = ""
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    operation: PluginOperation = PluginOperation.INSTALL
    result: Optional[Dict[str, Any]] = None

    def to_dict(self) -> dict:
        """转换为字典格式（时间字段为 ISO 8601）。"""
        operation_value = self.operation.value if isinstance(self.operation, Enum) else str(self.operation)
        return {
            'task_id': self.task_id,
            'plugin_name': self.plugin_name,
            'github_url': self.github_url,
            'stage': _stage_value(self.stage),
            'progress': self.progress,
            'current_package': self.current_package,
            'status': self.status.value if isinstance(self.status, Enum) else str(self.status),
            'error_message': self.error_message,
            'log_path': self.log_path,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'finished_at': self.finished_at.isoformat() if self.finished_at else None,
            'operation': operation_value,
            'result': self.result,
        }

    def is_active(self) -> bool:
        """任务是否仍在排队或执行中。"""
        return self.status in (InstallStatus.PENDING, InstallStatus.RUNNING)

    def update_progress(self, stage: Any, progress: float, current_package: str = "") -> None:
        """更新任务进度；终态由 mark_success / mark_failed 显式设置。"""
        stage_str = _stage_value(stage)
        self.stage = stage_str
        try:
            value = float(progress)
        except (TypeError, ValueError):
            value = self.progress
        self.progress = min(100.0, max(0.0, value))
        self.current_package = current_package

        if stage_str == InstallStage.SUCCESS.value:
            self.status = InstallStatus.SUCCESS
            self.finished_at = datetime.now()
        elif stage_str == InstallStage.FAILED.value:
            self.status = InstallStatus.FAILED
            self.finished_at = datetime.now()
        else:
            self.status = InstallStatus.RUNNING

    def mark_failed(self, error_message: str, result: Optional[Dict[str, Any]] = None) -> None:
        """标记任务失败。"""
        self.stage = InstallStage.FAILED.value
        self.status = InstallStatus.FAILED
        self.error_message = error_message or "操作失败"
        self.finished_at = datetime.now()
        if result is not None:
            self.result = result

    def mark_success(self, result: Optional[Dict[str, Any]] = None) -> None:
        """标记任务成功。"""
        self.stage = InstallStage.SUCCESS.value
        self.status = InstallStatus.SUCCESS
        self.progress = 100.0
        self.finished_at = datetime.now()
        if result is not None:
            self.result = result
