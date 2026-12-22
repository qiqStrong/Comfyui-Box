"""
日志查看、清理、备份与定时维护。

统一管理两类日志：
- system：ComfyUI-Box 自身运行日志（<运行数据根>/logs/comfyui-box_*.log）
- comfyui：ComfyUI 终端日志（<运行数据根>/logs/comfyui/comfyui_*.log）

所有路径参数都会做目录归属校验，防止前端传入任意路径读取/删除文件。
"""

from __future__ import annotations

import logging
import re
import threading
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.src.utils.logger import (
    LOG_FILE_BASE_NAME,
    cleanup_old_logs,
    cleanup_old_logs_by_count,
)

SYSTEM_LOG_PATTERN = re.compile(
    rf"^{LOG_FILE_BASE_NAME}_\d{{8}}(?:_\d{{6}})?(?:_\d+)?\.log$"
)
COMFYUI_LOG_PATTERN = re.compile(r"^comfyui_\d{8}_\d{6}(?:_\d+)?\.log$")
BACKUP_PREFIX = "logs_backup_"
MAX_READ_BYTES = 512 * 1024

DEFAULT_LOGGING_SETTINGS: Dict[str, Any] = {
    "level": "INFO",
    "keepDays": 30,
    "maxFileSize": 100 * 1024 * 1024,
    "maxFiles": 10,
    "autoCleanup": True,
    "cleanupIntervalHours": 24,
    "autoBackup": False,
    "backupKeepCount": 10,
}

_scheduler_lock = threading.Lock()
_scheduler_thread: Optional[threading.Thread] = None
_scheduler_stop_event = threading.Event()


def format_size(size_bytes: int) -> str:
    """把字节数格式化为易读文本。"""
    value = float(max(0, size_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def _resolve_dirs(
    base_dir: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
) -> tuple[Path, Path, Path]:
    """返回 (logs 根目录, comfyui 日志目录, 备份目录)。"""
    from backend.src.utils.paths import get_backup_dir, get_log_dir

    logs_root = Path(base_dir) if base_dir is not None else get_log_dir()
    comfyui_dir = logs_root / "comfyui"
    backups = Path(backup_dir) if backup_dir is not None else get_backup_dir("logs")
    return logs_root, comfyui_dir, backups


def _log_directory(kind: str, base_dir: Optional[Path] = None) -> Path:
    logs_root, comfyui_dir, _backups = _resolve_dirs(base_dir)
    if kind == "comfyui":
        return comfyui_dir
    if kind == "system":
        return logs_root
    raise ValueError(f"未知日志类型: {kind}")


def _pattern_for(kind: str) -> re.Pattern:
    return COMFYUI_LOG_PATTERN if kind == "comfyui" else SYSTEM_LOG_PATTERN


def _get_current_system_log_file() -> Optional[Path]:
    """从日志处理器获取当前正在写入的系统日志文件。"""
    logger_obj = logging.getLogger("Comfyui-Box")
    for handler in logger_obj.handlers:
        current_file = getattr(handler, "current_file", None)
        if current_file:
            return Path(current_file)
    return None


def _validate_log_path(file_path: str, directory: Path, pattern: re.Pattern) -> Path:
    """校验日志路径位于指定目录且文件名合法，返回解析后的绝对路径。"""
    base = directory.resolve()
    candidate = Path(file_path)
    if not candidate.is_absolute():
        candidate = base / candidate.name
    resolved = candidate.resolve()
    try:
        resolved.relative_to(base)
    except ValueError as exc:
        raise ValueError("非法日志路径") from exc
    if not pattern.match(resolved.name):
        raise ValueError("日志文件名不符合规范")
    if not resolved.is_file():
        raise ValueError("日志文件不存在")
    return resolved


def _file_entry(file_path: Path, current_file: Optional[Path] = None) -> Dict[str, Any]:
    stat = file_path.stat()
    resolved = file_path.resolve()
    is_current = bool(current_file and current_file.exists() and resolved == current_file.resolve())
    return {
        "path": str(resolved),
        "name": file_path.name,
        "size": stat.st_size,
        "size_formatted": format_size(stat.st_size),
        "created_time": datetime.fromtimestamp(stat.st_ctime).strftime("%Y-%m-%d %H:%M:%S"),
        "modified_time": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        "modified_ts": stat.st_mtime,
        "is_current": is_current,
    }


def list_log_files(kind: str = "system", base_dir: Optional[Path] = None) -> Dict[str, Any]:
    """列出指定类型的日志文件（按修改时间倒序）。"""
    try:
        directory = _log_directory(kind, base_dir)
        pattern = _pattern_for(kind)
        current_file = _get_current_system_log_file() if kind == "system" else None
        if not directory.exists():
            return {
                "success": True,
                "kind": kind,
                "directory": str(directory),
                "log_files": [],
                "total_size": 0,
            }

        files: List[Dict[str, Any]] = []
        for file_path in directory.iterdir():
            if not file_path.is_file() or not pattern.match(file_path.name):
                continue
            try:
                files.append(_file_entry(file_path, current_file))
            except OSError:
                continue
        files.sort(key=lambda item: item["modified_ts"], reverse=True)
        total_size = sum(item["size"] for item in files)
        for item in files:
            item.pop("modified_ts", None)
        return {
            "success": True,
            "kind": kind,
            "directory": str(directory),
            "log_files": files,
            "total_size": total_size,
            "total_size_formatted": format_size(total_size),
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def read_log_file(
    kind: str = "system",
    file_path: Optional[str] = None,
    base_dir: Optional[Path] = None,
    max_bytes: int = MAX_READ_BYTES,
) -> Dict[str, Any]:
    """读取日志文件尾部内容（默认当前/最新文件，超长只读尾部）。"""
    try:
        directory = _log_directory(kind, base_dir)
        pattern = _pattern_for(kind)

        target: Optional[Path] = None
        if file_path:
            target = _validate_log_path(file_path, directory, pattern)
        else:
            if kind == "system":
                current = _get_current_system_log_file()
                if current and current.exists() and current.resolve().parent == directory.resolve():
                    target = current.resolve()
            if target is None:
                listing = list_log_files(kind, base_dir)
                entries = listing.get("log_files", []) if listing.get("success") else []
                if entries:
                    target = _validate_log_path(entries[0]["path"], directory, pattern)

        if target is None:
            return {"success": False, "error": "没有可用的日志文件"}

        size = target.stat().st_size
        with open(target, "rb") as file_handle:
            truncated = size > max_bytes
            if truncated:
                file_handle.seek(size - max_bytes)
            raw = file_handle.read()
        content = raw.decode("utf-8", errors="replace")
        return {
            "success": True,
            "kind": kind,
            "file_path": str(target),
            "name": target.name,
            "size": size,
            "size_formatted": format_size(size),
            "truncated": truncated,
            "content": content,
        }
    except ValueError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def _cleanup_by_age(
    directory: Path,
    pattern: re.Pattern,
    keep_days: int,
    current_time: Optional[datetime] = None,
) -> int:
    """按修改时间删除超过保留天数的匹配文件。"""
    if not directory.exists():
        return 0
    now = current_time or datetime.now()
    cutoff = now - timedelta(days=max(1, int(keep_days)))
    deleted = 0
    for file_path in directory.iterdir():
        if not file_path.is_file() or not pattern.match(file_path.name):
            continue
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime < cutoff:
                file_path.unlink()
                deleted += 1
        except OSError as exc:
            logging.getLogger("Comfyui-Box").warning(
                "[日志清理] 无法删除日志文件 %s: %s", file_path, exc
            )
    return deleted


def cleanup_logs(
    keep_days: int = 30,
    max_files: int = 10,
    base_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """执行一次日志清理：系统日志按天数+文件数，ComfyUI 日志按天数。"""
    try:
        logs_root, comfyui_dir, _backups = _resolve_dirs(base_dir)
        keep_days = max(1, int(keep_days))
        max_files = max(1, int(max_files))

        system_by_age = cleanup_old_logs(logs_root, keep_days=keep_days)
        system_by_count = cleanup_old_logs_by_count(logs_root, keep_count=max_files)
        comfyui_by_age = _cleanup_by_age(comfyui_dir, COMFYUI_LOG_PATTERN, keep_days)
        total_deleted = system_by_age + system_by_count + comfyui_by_age
        return {
            "success": True,
            "deleted": {
                "system_by_age": system_by_age,
                "system_by_count": system_by_count,
                "comfyui_by_age": comfyui_by_age,
            },
            "total_deleted": total_deleted,
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def _collect_log_files(logs_root: Path, comfyui_dir: Path) -> List[tuple[Path, str]]:
    """收集可备份的日志文件及其在压缩包内的路径。"""
    collected: List[tuple[Path, str]] = []
    if logs_root.exists():
        for file_path in logs_root.iterdir():
            if file_path.is_file() and SYSTEM_LOG_PATTERN.match(file_path.name):
                collected.append((file_path, f"system/{file_path.name}"))
    if comfyui_dir.exists():
        for file_path in comfyui_dir.iterdir():
            if file_path.is_file() and COMFYUI_LOG_PATTERN.match(file_path.name):
                collected.append((file_path, f"comfyui/{file_path.name}"))
    return collected


def list_log_backups(backup_dir: Optional[Path] = None) -> Dict[str, Any]:
    """列出日志备份压缩包（按修改时间倒序）。"""
    try:
        _logs_root, _comfyui_dir, backups = _resolve_dirs(backup_dir=backup_dir)
        if not backups.exists():
            return {"success": True, "backup_directory": str(backups), "backups": []}
        entries: List[Dict[str, Any]] = []
        for file_path in backups.iterdir():
            if (
                not file_path.is_file()
                or not file_path.name.startswith(BACKUP_PREFIX)
                or file_path.suffix != ".zip"
            ):
                continue
            try:
                stat = file_path.stat()
                entries.append(
                    {
                        "path": str(file_path.resolve()),
                        "name": file_path.name,
                        "size": stat.st_size,
                        "size_formatted": format_size(stat.st_size),
                        "created_time": datetime.fromtimestamp(stat.st_mtime).strftime(
                            "%Y-%m-%d %H:%M:%S"
                        ),
                        "modified_ts": stat.st_mtime,
                    }
                )
            except OSError:
                continue
        entries.sort(key=lambda item: item["modified_ts"], reverse=True)
        for item in entries:
            item.pop("modified_ts", None)
        return {
            "success": True,
            "backup_directory": str(backups),
            "backups": entries,
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def _prune_backups(backups_dir: Path, keep_count: int) -> int:
    listing = list_log_backups(backup_dir=backups_dir)
    entries = listing.get("backups", []) if listing.get("success") else []
    keep_count = max(1, int(keep_count))
    if len(entries) <= keep_count:
        return 0
    pruned = 0
    for item in entries[keep_count:]:
        try:
            Path(item["path"]).unlink()
            pruned += 1
        except OSError:
            continue
    return pruned


def create_log_backup(
    base_dir: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
    keep_count: int = 10,
    current_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """把当前所有系统/ComfyUI 日志打包为 zip 备份。"""
    try:
        logs_root, comfyui_dir, backups = _resolve_dirs(base_dir, backup_dir)
        collected = _collect_log_files(logs_root, comfyui_dir)
        if not collected:
            return {"success": False, "error": "没有可备份的日志文件"}

        backups.mkdir(parents=True, exist_ok=True)
        now = current_time or datetime.now()
        timestamp = now.strftime("%Y%m%d_%H%M%S")
        archive_path = backups / f"{BACKUP_PREFIX}{timestamp}.zip"
        sequence = 1
        while archive_path.exists():
            archive_path = backups / f"{BACKUP_PREFIX}{timestamp}_{sequence}.zip"
            sequence += 1

        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file_path, arcname in collected:
                archive.write(file_path, arcname)

        stat = archive_path.stat()
        pruned = _prune_backups(backups, keep_count)
        return {
            "success": True,
            "backup": {
                "path": str(archive_path.resolve()),
                "name": archive_path.name,
                "size": stat.st_size,
                "size_formatted": format_size(stat.st_size),
                "created_time": datetime.fromtimestamp(stat.st_mtime).strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
                "file_count": len(collected),
            },
            "pruned": pruned,
        }
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def delete_log_backup(
    file_path: str,
    backup_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """删除指定的日志备份压缩包。"""
    try:
        _logs_root, _comfyui_dir, backups = _resolve_dirs(backup_dir=backup_dir)
        base = backups.resolve()
        candidate = Path(file_path)
        if not candidate.is_absolute():
            candidate = base / candidate.name
        resolved = candidate.resolve()
        try:
            resolved.relative_to(base)
        except ValueError as exc:
            raise ValueError("非法备份路径") from exc
        if not resolved.name.startswith(BACKUP_PREFIX) or resolved.suffix != ".zip":
            raise ValueError("备份文件名不符合规范")
        if not resolved.is_file():
            raise ValueError("备份文件不存在")
        resolved.unlink()
        return {"success": True, "deleted": str(resolved)}
    except ValueError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        return {"success": False, "error": str(exc)}


def get_log_settings() -> Dict[str, Any]:
    """读取日志设置（带默认值补齐），失败时返回默认值。"""
    try:
        from backend.src.core.settings_manager import SettingsManager

        return SettingsManager().get_log_settings()
    except Exception:
        return dict(DEFAULT_LOGGING_SETTINGS)


def apply_max_file_size(max_bytes: int) -> int:
    """把新的单文件大小上限应用到正在运行的日志处理器（立即生效）。"""
    logger_obj = logging.getLogger("Comfyui-Box")
    updated = 0
    for handler in logger_obj.handlers:
        if hasattr(handler, "max_bytes") and hasattr(handler, "current_file"):
            try:
                handler.max_bytes = max(1024 * 1024, int(max_bytes))
                updated += 1
            except (TypeError, ValueError):
                continue
    return updated


def run_scheduled_maintenance_once(
    base_dir: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """按当前设置执行一次维护：可选的清理前备份 + 清理。"""
    settings = get_log_settings()
    if not settings.get("autoCleanup", True):
        return {"success": True, "skipped": True}

    backup_result: Optional[Dict[str, Any]] = None
    if settings.get("autoBackup", False):
        backup_result = create_log_backup(
            base_dir=base_dir,
            backup_dir=backup_dir,
            keep_count=int(settings.get("backupKeepCount", 10)),
        )

    cleanup_result = cleanup_logs(
        keep_days=int(settings.get("keepDays", 30)),
        max_files=int(settings.get("maxFiles", 10)),
        base_dir=base_dir,
    )
    return {
        "success": bool(cleanup_result.get("success")),
        "backup": backup_result,
        "cleanup": cleanup_result,
    }


def _scheduler_loop(initial_run: bool) -> None:
    last_run = 0.0
    if initial_run:
        try:
            run_scheduled_maintenance_once()
        except Exception as exc:  # pragma: no cover - 后台线程保护
            logging.getLogger("Comfyui-Box").warning("[日志维护] 启动时维护失败: %s", exc)
        last_run = time.time()

    while not _scheduler_stop_event.is_set():
        # 每 60 秒检查一次配置，便于设置修改后及时生效
        if _scheduler_stop_event.wait(60):
            return
        try:
            settings = get_log_settings()
            if not settings.get("autoCleanup", True):
                last_run = time.time()
                continue
            interval_hours = max(1, int(settings.get("cleanupIntervalHours", 24)))
            if time.time() - last_run >= interval_hours * 3600:
                run_scheduled_maintenance_once()
                last_run = time.time()
        except Exception as exc:  # pragma: no cover - 后台线程保护
            logging.getLogger("Comfyui-Box").warning("[日志维护] 定时维护失败: %s", exc)


def start_log_maintenance_scheduler(initial_run: bool = True) -> bool:
    """启动日志定时维护线程（幂等）。"""
    global _scheduler_thread
    with _scheduler_lock:
        if _scheduler_thread and _scheduler_thread.is_alive():
            return False
        _scheduler_stop_event.clear()
        _scheduler_thread = threading.Thread(
            target=_scheduler_loop,
            args=(initial_run,),
            name="LogMaintenanceScheduler",
            daemon=True,
        )
        _scheduler_thread.start()
        return True


def stop_log_maintenance_scheduler(timeout: float = 2.0) -> None:
    """停止日志定时维护线程（供测试/退出使用）。"""
    global _scheduler_thread
    _scheduler_stop_event.set()
    thread = _scheduler_thread
    if thread and thread.is_alive():
        thread.join(timeout=timeout)
    _scheduler_thread = None
