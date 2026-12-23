"""插件安装任务池适配器

安装任务已并入统一 PluginTaskPool（与更新/切换/卸载/启停/依赖安装共用调度）：
- 提交后立即返回 task_id，任务初始状态为 PENDING（排队中），不阻塞前端
- 同一插件严格按提交顺序串行，不同插件最多并行 max_workers 个
- 依赖安装（pip）通过全局 PIP_INSTALL_LOCK 串行，避免并发写 site-packages
- 运行中的安装任务通过取消钩子终止进程并清理目录
"""

import time
from datetime import datetime  # noqa: F401
from pathlib import Path
from typing import Callable, Dict, Optional

from ..plugin.plugin_task_pool import (
    CANCELLED_MESSAGE,
    DEFAULT_MAX_WORKERS,
    PluginTaskPool,
)
from ..plugin.plugin_locks import PIP_INSTALL_LOCK
from ..plugin.task_models import InstallStage, InstallStatus, InstallTask, PluginOperation
from .constants import ERROR_GIT_CLONE_FAILED
from .logger import MarketplaceLogger

MAX_COMPLETED_TASKS = 50
WAITING_DEPS_MESSAGE = "等待其他任务的依赖安装完成..."


def extract_plugin_name(github_url: str) -> str:
    """从 GitHub 地址提取插件目录名（去掉末尾斜杠与 .git 后缀）。"""
    plugin_name = github_url.rstrip('/').split('/')[-1]
    if plugin_name.endswith('.git'):
        plugin_name = plugin_name[:-4]
    return plugin_name


def _notify(progress_callback: Optional[Callable[[Dict], None]], task: InstallTask) -> None:
    """安全地向前端推送任务状态快照。"""
    if not progress_callback:
        return
    try:
        progress_callback(task.to_dict())
    except Exception:
        pass


def _is_cancelled(task: InstallTask) -> bool:
    """任务是否已被用户取消（取消复用 FAILED 状态并以固定原因标记）。"""
    return task.status == InstallStatus.FAILED and task.error_message == CANCELLED_MESSAGE


class InstallTaskPool:
    """安装任务池适配器：把安装提交到统一 PluginTaskPool。"""

    def __init__(self, engine, max_workers: int = DEFAULT_MAX_WORKERS, pool: Optional[PluginTaskPool] = None):
        self.engine = engine
        if pool is None:
            pool = PluginTaskPool(
                max_workers=max_workers,
                pip_lock=getattr(engine, 'pip_lock', None) or PIP_INSTALL_LOCK,
            )
        self.pool = pool
        self.max_workers = pool.max_workers

    def submit(
        self,
        github_url: str,
        target_dir: Path,
        python_path: Path,
        auto_install_deps: bool,
        progress_callback: Optional[Callable[[Dict], None]] = None,
    ) -> Dict:
        """提交安装任务，立即返回 task_id（不等待安装完成）。"""
        plugin_name = extract_plugin_name(github_url)
        log_file = MarketplaceLogger.create_install_log_file(plugin_name)

        def worker(task: InstallTask, _pool: PluginTaskPool) -> Dict:
            _execute_install_workflow(
                engine=self.engine,
                task=task,
                github_url=github_url,
                target_dir=Path(target_dir),
                python_path=Path(python_path),
                auto_install_deps=auto_install_deps,
                log_file=Path(task.log_path) if task.log_path else log_file,
                progress_callback=progress_callback,
            )
            if task.status == InstallStatus.SUCCESS:
                return {'success': True}
            if task.status == InstallStatus.FAILED:
                return {'success': False, 'error': task.error_message or '安装失败'}
            return {'success': True}

        def on_cancel(task: InstallTask) -> Dict:
            return self.engine._cancel_running_install(task)

        result = self.pool.submit(
            PluginOperation.INSTALL,
            plugin_name,
            worker,
            plugin_key=plugin_name,
            github_url=github_url,
            log_path=str(log_file),
            initial_stage=InstallStage.CLONING.value,
            on_cancel=on_cancel,
        )
        if not result.get('success'):
            return result

        self.engine.logger.info(
            f"[任务池] 安装任务已入队: {plugin_name} (task_id={result.get('task_id')})"
        )
        MarketplaceLogger.write_to_install_log(log_file, f"开始安装插件: {plugin_name}", "INFO")
        MarketplaceLogger.write_to_install_log(log_file, f"任务 ID: {result.get('task_id')}", "INFO")
        result['message'] = f'安装任务已加入队列: {plugin_name}'
        result['log_path'] = str(log_file)
        return result

    def shutdown(self, wait: bool = False) -> None:
        self.pool.shutdown(wait=wait)


def install_plugin_async(
    engine,
    github_url: str,
    target_dir: Path,
    python_path: Path,
    auto_install_deps: bool,
    progress_callback: Optional[Callable[[Dict], None]] = None,
) -> Dict:
    """提交插件安装任务到统一任务池（兼容旧函数签名，立即返回 task_id）。"""
    return engine.get_task_pool().submit(
        github_url=github_url,
        target_dir=target_dir,
        python_path=python_path,
        auto_install_deps=auto_install_deps,
        progress_callback=progress_callback,
    )


def _execute_install_workflow(
    engine,
    task: InstallTask,
    github_url: str,
    target_dir: Path,
    python_path: Path,
    auto_install_deps: bool,
    log_file: Path,
    progress_callback: Optional[Callable[[Dict], None]] = None,
) -> None:
    """执行单个安装任务的工作流：克隆 → 检查依赖 → 安装依赖。"""
    task_id = task.task_id
    plugin_name = task.plugin_name

    if auto_install_deps:
        progress_ranges = {
            InstallStage.CLONING: (0.0, 40.0),
            InstallStage.CHECKING_DEPS: (40.0, 50.0),
            InstallStage.INSTALLING_DEPS: (50.0, 100.0),
        }
    else:
        progress_ranges = {InstallStage.CLONING: (0.0, 100.0)}

    # 阶段 1：克隆仓库
    task.current_package = ""
    task.update_progress(InstallStage.CLONING, 0.0, "")
    _notify(progress_callback, task)
    engine.logger.info(
        f"[任务池] 开始执行安装任务: {plugin_name} (task_id={task_id})"
    )

    def clone_progress(percent: float):
        start, end = progress_ranges[InstallStage.CLONING]
        mapped_progress = start + (percent / 100.0) * (end - start)
        task.current_package = ""
        task.update_progress(InstallStage.CLONING, mapped_progress, "")
        _notify(progress_callback, task)

    clone_success = engine._clone_repository(
        github_url,
        target_dir,
        log_file,
        task_id,
        clone_progress,
    )

    if _is_cancelled(task):
        return

    if not clone_success:
        task.mark_failed(ERROR_GIT_CLONE_FAILED)
        _notify(progress_callback, task)
        return

    start, end = progress_ranges[InstallStage.CLONING]
    task.current_package = ""
    task.update_progress(InstallStage.CLONING, end, "")
    _notify(progress_callback, task)
    engine.logger.info(f"[任务池] 克隆阶段完成，进度: {end}%")

    if not auto_install_deps:
        task.mark_success()
        _notify(progress_callback, task)
        engine.logger.info(f"插件 {plugin_name} 安装成功（已跳过依赖安装）")
        return

    # 给前端留出渲染克隆完成状态的时间
    time.sleep(0.1)

    # 阶段 2：检查依赖
    engine.logger.info("[任务池] 开始检查依赖")
    task.update_progress(InstallStage.CHECKING_DEPS, 40.0)
    _notify(progress_callback, task)

    plugin_dir = target_dir / plugin_name
    requirements_file = plugin_dir / "requirements.txt"
    if not requirements_file.exists():
        task.update_progress(InstallStage.CHECKING_DEPS, 100.0)
        task.mark_success()
        _notify(progress_callback, task)
        engine.logger.info(f"插件 {plugin_name} 安装成功（无依赖文件）")
        return

    time.sleep(0.1)

    # 阶段 3：安装依赖（全局 pip 锁串行执行）
    engine.logger.info("[任务池] 开始安装依赖")
    task.current_package = ""
    task.update_progress(InstallStage.INSTALLING_DEPS, 50.0, "")
    _notify(progress_callback, task)

    def deps_progress(package: str, percent: float):
        start, end = progress_ranges[InstallStage.INSTALLING_DEPS]
        mapped_progress = start + (percent / 100.0) * (end - start)
        task.update_progress(InstallStage.INSTALLING_DEPS, mapped_progress, package)
        _notify(progress_callback, task)

    acquired_immediately = engine.pip_lock.acquire(blocking=False)
    if not acquired_immediately:
        task.current_package = WAITING_DEPS_MESSAGE
        _notify(progress_callback, task)
        engine.pip_lock.acquire()
    try:
        if _is_cancelled(task):
            return
        if task.current_package == WAITING_DEPS_MESSAGE:
            task.current_package = ""
            _notify(progress_callback, task)
        deps_success = engine._install_dependencies(
            plugin_dir,
            python_path,
            log_file,
            task_id,
            deps_progress,
        )
    finally:
        engine.pip_lock.release()

    if _is_cancelled(task):
        return

    if not deps_success:
        task.mark_failed("依赖安装失败，但插件已克隆")
        _notify(progress_callback, task)
        return

    task.mark_success()
    _notify(progress_callback, task)
    engine.logger.info(f"插件 {plugin_name} 安装成功")
