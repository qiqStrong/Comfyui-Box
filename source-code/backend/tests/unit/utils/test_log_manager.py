"""日志管理工具单测：列表/读取/清理/备份/定时维护（全部在 tmp_path 下）。"""

import os
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from backend.src.utils import log_manager


def _write_log(path: Path, content: str = "line\n", mtime: datetime | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if mtime is not None:
        timestamp = mtime.timestamp()
        os.utime(path, (timestamp, timestamp))
    return path


@pytest.mark.unit
def test_列出系统与ComfyUI日志并过滤无关文件(tmp_path):
    logs_root = tmp_path / "logs"
    now = datetime.now()
    current = _write_log(logs_root / "comfyui-box_20261222_214719.log", "sys\n", now)
    older = _write_log(
        logs_root / "comfyui-box_20261221_170937.log", "old\n", now - timedelta(hours=1)
    )
    _write_log(logs_root / "requirements.txt", "ignore")
    comfy = _write_log(
        logs_root / "comfyui" / "comfyui_20261222_214800.log", "comfy\n", now
    )

    system_result = log_manager.list_log_files("system", base_dir=logs_root)
    assert system_result["success"] is True
    assert [item["name"] for item in system_result["log_files"]] == [current.name, older.name]
    assert system_result["total_size"] == current.stat().st_size + older.stat().st_size

    comfy_result = log_manager.list_log_files("comfyui", base_dir=logs_root)
    assert comfy_result["success"] is True
    assert [item["name"] for item in comfy_result["log_files"]] == [comfy.name]


@pytest.mark.unit
def test_读取日志支持尾部截断与路径校验(tmp_path):
    logs_root = tmp_path / "logs"
    target = _write_log(logs_root / "comfyui-box_20261222_214719.log", "0123456789")

    ok = log_manager.read_log_file("system", str(target), base_dir=logs_root, max_bytes=4)
    assert ok["success"] is True
    assert ok["content"] == "6789"
    assert ok["truncated"] is True

    outside = _write_log(tmp_path / "evil.log", "secret")
    denied = log_manager.read_log_file("system", str(outside), base_dir=logs_root)
    assert denied["success"] is False

    traversal = log_manager.read_log_file(
        "system", "../evil.log", base_dir=logs_root
    )
    assert traversal["success"] is False


@pytest.mark.unit
def test_清理日志按天数与最大文件数生效(tmp_path):
    logs_root = tmp_path / "logs"
    now = datetime.now()
    # 超过保留天数的旧系统日志（按文件名日期判断）
    old_system = _write_log(
        logs_root / "comfyui-box_20200101_000000.log", "old\n", now - timedelta(days=60)
    )
    # 6 个近期系统日志，按修改时间只保留最新 3 个
    recent_files = []
    for index in range(6):
        recent_files.append(
            _write_log(
                logs_root / f"comfyui-box_2026122{index}_120000.log",
                f"recent-{index}\n",
                now - timedelta(hours=6 - index),
            )
        )
    old_comfyui = _write_log(
        logs_root / "comfyui" / "comfyui_20200101_000000.log",
        "old-comfy\n",
        now - timedelta(days=60),
    )
    recent_comfyui = _write_log(
        logs_root / "comfyui" / "comfyui_20261222_120000.log", "new-comfy\n", now
    )

    result = log_manager.cleanup_logs(keep_days=30, max_files=3, base_dir=logs_root)

    assert result["success"] is True
    assert not old_system.exists()
    assert not old_comfyui.exists()
    assert recent_comfyui.exists()
    remaining_system = [
        path for path in recent_files if path.exists()
    ]
    assert len(remaining_system) == 3
    # 保留的是修改时间最新的 3 个
    assert set(remaining_system) == set(recent_files[-3:])
    assert result["deleted"]["comfyui_by_age"] == 1
    assert result["deleted"]["system_by_count"] == 3


@pytest.mark.unit
def test_备份创建列表清理与删除校验(tmp_path):
    logs_root = tmp_path / "logs"
    backup_dir = tmp_path / "backups"
    now = datetime.now()
    _write_log(logs_root / "comfyui-box_20261222_214719.log", "sys\n", now)
    _write_log(logs_root / "comfyui" / "comfyui_20261222_214800.log", "comfy\n", now)

    created = log_manager.create_log_backup(
        base_dir=logs_root, backup_dir=backup_dir, keep_count=2
    )
    assert created["success"] is True
    archive_path = Path(created["backup"]["path"])
    assert archive_path.exists()
    assert created["backup"]["file_count"] == 2

    with zipfile.ZipFile(archive_path) as archive:
        assert set(archive.namelist()) == {
            "system/comfyui-box_20261222_214719.log",
            "comfyui/comfyui_20261222_214800.log",
        }

    # 再创建 2 份，验证按 keep_count 清理最旧备份
    for offset in (1, 2):
        log_manager.create_log_backup(
            base_dir=logs_root,
            backup_dir=backup_dir,
            keep_count=2,
            current_time=now + timedelta(seconds=offset),
        )
    listing = log_manager.list_log_backups(backup_dir=backup_dir)
    assert listing["success"] is True
    assert len(listing["backups"]) == 2
    assert all(item["name"].startswith("logs_backup_") for item in listing["backups"])

    # 越权路径拒绝删除
    outside = _write_log(tmp_path / "logs_backup_evil.zip", "x")
    denied = log_manager.delete_log_backup(str(outside), backup_dir=backup_dir)
    assert denied["success"] is False
    assert outside.exists()

    target = listing["backups"][0]["path"]
    deleted = log_manager.delete_log_backup(target, backup_dir=backup_dir)
    assert deleted["success"] is True
    assert not Path(target).exists()


@pytest.mark.unit
def test_定时维护按设置执行备份与清理(tmp_path, monkeypatch):
    logs_root = tmp_path / "logs"
    backup_dir = tmp_path / "backups"
    now = datetime.now()
    _write_log(logs_root / "comfyui-box_20200101_000000.log", "old\n", now - timedelta(days=90))
    _write_log(logs_root / "comfyui-box_20261222_214719.log", "new\n", now)

    monkeypatch.setattr(
        log_manager,
        "get_log_settings",
        lambda: {
            "keepDays": 30,
            "maxFiles": 10,
            "autoCleanup": True,
            "autoBackup": True,
            "backupKeepCount": 5,
        },
    )

    result = log_manager.run_scheduled_maintenance_once(
        base_dir=logs_root, backup_dir=backup_dir
    )
    assert result["success"] is True
    assert result["backup"]["success"] is True
    assert result["cleanup"]["success"] is True
    assert not (logs_root / "comfyui-box_20200101_000000.log").exists()

    monkeypatch.setattr(
        log_manager,
        "get_log_settings",
        lambda: {"autoCleanup": False},
    )
    skipped = log_manager.run_scheduled_maintenance_once(
        base_dir=logs_root, backup_dir=backup_dir
    )
    assert skipped["skipped"] is True


@pytest.mark.unit
def test_设置默认值包含外观与日志管理字段(tmp_path):
    from backend.src.core.settings_manager import SettingsManager

    manager = SettingsManager(config_dir=str(tmp_path))
    defaults = manager.get_default_config()

    assert defaults["appearance"]["uiScale"] == 1.0
    assert defaults["appearance"]["fontFamily"] == "system"
    assert defaults["appearance"]["fontSize"] == 16
    logging_defaults = defaults["logging"]
    assert logging_defaults["maxFiles"] == 10
    assert logging_defaults["autoCleanup"] is True
    assert logging_defaults["cleanupIntervalHours"] == 24
    assert logging_defaults["autoBackup"] is False
    assert logging_defaults["backupKeepCount"] == 10

    manager.update_settings({"logging": {"keepDays": 7, "maxFiles": 3}})
    merged = manager.get_log_settings()
    assert merged["keepDays"] == 7
    assert merged["maxFiles"] == 3
    assert merged["maxFileSize"] == 104857600
