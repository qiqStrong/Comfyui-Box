"""
插件备份工具

提供插件更新前的备份和失败时的回滚功能。
参考核心版本管理(backend/updater/updater.py)的备份机制实现。

安全约束：
- 备份必须排除 .git 等大目录（既避免权限错误，也避免回滚时破坏版本库）
- 每个备份目录使用唯一名称，允许不同插件并发更新
- 活跃备份不会被 cleanup_old_backups 清理（避免并发更新时回滚源被删）
- 恢复时先完整复制到临时目录再替换，禁止先删除原目录再拷贝
"""

import os
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Optional, List
from datetime import datetime

from backend.src.utils.logger import app_logger as logger
from backend.src.utils.file_utils import force_remove_directory


BACKUP_EXCLUDE_PATTERNS = [
    '.git',           # Git 仓库目录(太大,且可通过 Git 恢复)
    '__pycache__',    # Python 缓存目录
    'node_modules',   # Node.js 依赖目录(如果有)
    '.pytest_cache',  # pytest 缓存
    '.mypy_cache',    # mypy 缓存
    '*.pyc',          # Python 编译文件
    '*.pyo',          # Python 优化编译文件
    '*.pyd',          # Python 动态链接库
    '.DS_Store',      # macOS 系统文件
    'Thumbs.db',      # Windows 缩略图缓存
]

BACKUP_DIR_NAME = 'Comfyui-Box_Plugin_Backups'
MAX_BACKUP_COUNT = 10  # 保留最近10个非活跃备份

# 正在被更新流程使用的备份（回滚完成后才释放），清理旧备份时必须跳过
_active_backup_paths = set()
_active_backup_lock = threading.Lock()


def _should_exclude(path: Path) -> bool:
    """
    检查路径名是否应该被排除
    
    Args:
        path: 要检查的路径
        
    Returns:
        True: 应该排除
        False: 不应该排除
    """
    name = path.name
    
    for pattern in BACKUP_EXCLUDE_PATTERNS:
        if pattern.startswith('*'):
            if name.endswith(pattern[1:]):
                return True
        elif name == pattern:
            return True
    
    return False


def _is_excluded_relative(plugin_path: Path, item: Path) -> bool:
    """
    按相对路径判断是否排除。

    rglob 会进入 .git/objects 等子目录，只比较 item.name 无法命中父目录名；
    这里检查路径中任意一段即可覆盖 .git/** 与 __pycache__/**。
    """
    try:
        rel_path = item.relative_to(plugin_path)
    except ValueError:
        return _should_exclude(item)

    for part in rel_path.parts:
        if _should_exclude(Path(part)):
            return True
    return False


def _get_backup_base_dir() -> Path:
    """
    获取备份基础目录
    
    Returns:
        备份基础目录路径
    """
    return Path(tempfile.gettempdir()) / BACKUP_DIR_NAME


def _create_unique_backup_dir(backup_base: Path, plugin_name: str) -> Path:
    """创建唯一备份目录，避免同一秒并发备份写入同一个目录"""
    base_ts = time.time_ns()
    for attempt in range(1000):
        candidate = backup_base / f"backup_{base_ts + attempt}_{plugin_name}"
        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            continue
    fallback = backup_base / f"backup_{base_ts}_{plugin_name}_{uuid.uuid4().hex[:8]}"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


def _mark_backup_active(backup_path: Path) -> None:
    with _active_backup_lock:
        _active_backup_paths.add(str(backup_path))


def _mark_backup_inactive(backup_path: Path) -> None:
    with _active_backup_lock:
        _active_backup_paths.discard(str(backup_path))


def _is_backup_active(backup_path: Path) -> bool:
    with _active_backup_lock:
        return str(backup_path) in _active_backup_paths


def backup_plugin(plugin_path: Path) -> Optional[Path]:
    """
    备份单个插件目录
    
    Args:
        plugin_path: 插件目录路径
        
    Returns:
        备份目录路径,失败返回 None
    """
    try:
        if not plugin_path.exists() or not plugin_path.is_dir():
            logger.error(f"[PluginBackup] 插件目录不存在或不是目录: {plugin_path}")
            return None
        
        plugin_name = plugin_path.name
        
        backup_base = _get_backup_base_dir()
        backup_base.mkdir(parents=True, exist_ok=True)
        
        backup_dir = _create_unique_backup_dir(backup_base, plugin_name)
        _mark_backup_active(backup_dir)
        
        logger.info(f"[PluginBackup] 开始备份插件: {plugin_name} -> {backup_dir}")
        
        copied_count = 0
        skipped_count = 0
        failed_count = 0
        
        for dirpath, dirnames, filenames in os.walk(plugin_path):
            # 在遍历阶段直接剪枝，避免进入 .git 等大目录（也避开只读 pack 文件）
            dirnames[:] = [d for d in dirnames if not _should_exclude(Path(d))]
            current_dir = Path(dirpath)

            for filename in filenames:
                if _should_exclude(Path(filename)):
                    skipped_count += 1
                    continue

                src_file = current_dir / filename
                if not src_file.is_file():
                    continue
                rel_path = src_file.relative_to(plugin_path)
                dst_file = backup_dir / rel_path
                
                try:
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dst_file)
                    copied_count += 1
                except PermissionError as pe:
                    logger.warning(f"[PluginBackup] 权限错误,跳过: {rel_path} - {pe}")
                    failed_count += 1
                except Exception as e:
                    logger.warning(f"[PluginBackup] 复制失败,跳过: {rel_path} - {e}")
                    failed_count += 1
        
        if copied_count == 0:
            logger.error(f"[PluginBackup] 备份失败: {plugin_name} 没有可备份的文件，取消本次备份")
            cleanup_backup(backup_dir)
            return None

        logger.info(
            f"[PluginBackup] 备份完成: {plugin_name}, "
            f"复制 {copied_count} 个文件, 跳过 {skipped_count} 个文件, 失败 {failed_count} 个文件"
        )
        
        cleanup_old_backups()
        
        return backup_dir
        
    except Exception as e:
        logger.error(f"[PluginBackup] 备份失败: {plugin_path.name} - {e}")
        import traceback
        logger.error(traceback.format_exc())
        return None


def _copy_backup_to(backup_path: Path, target_dir: Path) -> tuple[int, int]:
    """把备份内容复制到目标目录（跳过 .git），返回 (成功数, 失败数)"""
    copied_count = 0
    failed_count = 0

    for item in backup_path.rglob('*'):
        rel_path = item.relative_to(backup_path)
        if any(part == '.git' for part in rel_path.parts):
            continue
        if not item.is_file():
            continue

        dst_file = target_dir / rel_path
        try:
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dst_file)
            copied_count += 1
        except PermissionError as pe:
            logger.warning(f"[PluginBackup] 权限错误,恢复失败: {rel_path} - {pe}")
            failed_count += 1
        except Exception as e:
            logger.warning(f"[PluginBackup] 恢复失败: {rel_path} - {e}")
            failed_count += 1

    return copied_count, failed_count


def restore_plugin(backup_path: Path, plugin_path: Path) -> bool:
    """
    从备份恢复插件
    
    流程：先完整复制备份到临时目录 → 原目录改名为 old → 临时目录改名为插件目录
    → 把 old 中的 .git 迁回 → 删除 old。
    任何一步失败都会尽量保留/回滚原目录，不会出现目录被删空只剩 .git 的状态。
    
    Args:
        backup_path: 备份目录路径
        plugin_path: 插件目录路径
        
    Returns:
        是否成功恢复
    """
    staging_dir = None
    old_dir = None
    try:
        if not backup_path or not backup_path.exists() or not backup_path.is_dir():
            logger.error(f"[PluginBackup] 备份目录不存在: {backup_path}")
            return False
        
        plugin_name = plugin_path.name
        logger.info(f"[PluginBackup] 开始恢复插件: {backup_path} -> {plugin_path}")
        
        parent_dir = plugin_path.parent
        parent_dir.mkdir(parents=True, exist_ok=True)
        suffix = uuid.uuid4().hex[:8]
        staging_dir = parent_dir / f".{plugin_name}.restore-{suffix}"
        old_dir = parent_dir / f".{plugin_name}.old-{suffix}"
        if staging_dir.exists():
            force_remove_directory(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)

        # 1. 先把备份完整复制出来；失败则不碰原目录
        restored_count, failed_count = _copy_backup_to(backup_path, staging_dir)
        if restored_count == 0 or failed_count > 0:
            logger.error(
                f"[PluginBackup] 恢复中止: 备份不完整(成功 {restored_count}, 失败 {failed_count}), "
                f"保留原插件目录: {plugin_path}"
            )
            force_remove_directory(staging_dir)
            return False

        # 2. 原子替换：原目录改名备份，临时目录改名上线
        had_original = plugin_path.exists()
        if had_original:
            try:
                plugin_path.rename(old_dir)
            except Exception as e:
                logger.error(f"[PluginBackup] 无法移动现有插件目录(可能被占用)，保留原目录: {e}")
                force_remove_directory(staging_dir)
                return False

        try:
            staging_dir.rename(plugin_path)
        except Exception as e:
            logger.error(f"[PluginBackup] 替换插件目录失败，回滚原目录: {e}")
            if had_original and old_dir.exists():
                try:
                    old_dir.rename(plugin_path)
                except Exception as rollback_error:
                    logger.error(f"[PluginBackup] 回滚原目录失败，旧目录保留在 {old_dir}: {rollback_error}")
            force_remove_directory(staging_dir)
            return False

        # 3. 备份刻意排除 .git，这里把原仓库版本库迁回，避免丢失 Git 仓库
        if had_original and old_dir.exists():
            old_git = old_dir / '.git'
            if old_git.exists():
                target_git = plugin_path / '.git'
                try:
                    if target_git.exists():
                        force_remove_directory(target_git)
                    shutil.move(str(old_git), str(target_git))
                except Exception as e:
                    logger.error(f"[PluginBackup] 迁回 .git 失败，正在回滚原目录: {e}")
                    try:
                        force_remove_directory(plugin_path)
                        old_dir.rename(plugin_path)
                    except Exception as rollback_error:
                        logger.error(f"[PluginBackup] 回滚失败，旧目录保留在 {old_dir}: {rollback_error}")
                    return False

            force_remove_directory(old_dir)

        logger.info(
            f"[PluginBackup] 恢复完成: {plugin_name}, "
            f"恢复 {restored_count} 个文件, 失败 {failed_count} 个文件"
        )
        
        return True
        
    except Exception as e:
        logger.error(f"[PluginBackup] 恢复失败: {backup_path} -> {plugin_path} - {e}")
        import traceback
        logger.error(traceback.format_exc())
        if staging_dir is not None and staging_dir.exists():
            force_remove_directory(staging_dir)
        return False


def cleanup_backup(backup_path: Path) -> bool:
    """
    清理单个备份目录
    
    Args:
        backup_path: 备份目录路径
        
    Returns:
        是否成功清理
    """
    try:
        if not backup_path:
            return True
        _mark_backup_inactive(backup_path)
        if not backup_path.exists():
            return True
        
        force_remove_directory(backup_path)
        logger.debug(f"[PluginBackup] 清理备份: {backup_path}")
        return True
        
    except Exception as e:
        logger.warning(f"[PluginBackup] 清理备份失败: {backup_path} - {e}")
        return False


def cleanup_old_backups(max_count: int = MAX_BACKUP_COUNT) -> int:
    """
    清理旧备份,只保留最近的几个（活跃备份受保护，不参与清理）
    
    Args:
        max_count: 保留的最大备份数量
        
    Returns:
        清理的备份数量
    """
    try:
        backup_base = _get_backup_base_dir()
        
        if not backup_base.exists():
            return 0
        
        candidates = []
        for path in backup_base.glob('backup_*'):
            if _is_backup_active(path):
                continue
            try:
                candidates.append((path.stat().st_mtime, path))
            except FileNotFoundError:
                continue

        candidates.sort(key=lambda item: item[0], reverse=True)
        cleaned_count = 0
        for _, old_backup in candidates[max_count:]:
            try:
                force_remove_directory(old_backup)
                logger.debug(f"[PluginBackup] 清理旧备份: {old_backup.name}")
                cleaned_count += 1
            except Exception as e:
                logger.warning(f"[PluginBackup] 清理旧备份失败: {old_backup} - {e}")
        
        if cleaned_count > 0:
            logger.info(f"[PluginBackup] 清理了 {cleaned_count} 个旧备份")
        
        return cleaned_count
        
    except Exception as e:
        logger.error(f"[PluginBackup] 清理旧备份失败: {e}")
        return 0


def get_backup_info(backup_path: Path) -> Optional[dict]:
    """
    获取备份信息
    
    Args:
        backup_path: 备份目录路径
        
    Returns:
        备份信息字典,失败返回 None
    """
    try:
        if not backup_path.exists():
            return None
        
        stat = backup_path.stat()
        mtime = datetime.fromtimestamp(stat.st_mtime)
        
        parts = backup_path.name.split('_', 2)
        timestamp = int(parts[1]) if len(parts) >= 2 else 0
        plugin_name = parts[2] if len(parts) >= 3 else "unknown"
        
        file_count = sum(1 for _ in backup_path.rglob('*') if _.is_file())
        
        return {
            'path': str(backup_path),
            'plugin_name': plugin_name,
            'timestamp': timestamp,
            'created_at': mtime.isoformat(),
            'file_count': file_count,
            'size': stat.st_size,
        }
        
    except Exception as e:
        logger.error(f"[PluginBackup] 获取备份信息失败: {backup_path} - {e}")
        return None


def list_all_backups() -> List[dict]:
    """
    列出所有备份
    
    Returns:
        备份信息列表
    """
    try:
        backup_base = _get_backup_base_dir()
        
        if not backup_base.exists():
            return []
        
        backups = []
        for backup_dir in backup_base.glob('backup_*'):
            info = get_backup_info(backup_dir)
            if info:
                backups.append(info)
        
        backups.sort(key=lambda x: x['timestamp'], reverse=True)
        
        return backups
        
    except Exception as e:
        logger.error(f"[PluginBackup] 列出备份失败: {e}")
        return []
