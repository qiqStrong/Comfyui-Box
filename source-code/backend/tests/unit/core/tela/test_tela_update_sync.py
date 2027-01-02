"""安装完成后的更新状态同步测试。"""

from backend.src.bridge.domains.tela_domain import TelaDomain
from backend.src.core.tela import tela_locator
from backend.src.core.tela.config_manager import TelaConfigManager


def _seed_cached_release(config_manager: TelaConfigManager, current_version: str = "") -> None:
    # checked_at 必须用当前时间：1 小时缓存窗口已过就会走真实网络检查，
    # 硬编码日期会在发布后数天挂掉（2026-12-30 在 2027-01-02 已超 1 小时）
    import time as _time
    config_manager.set_update_result({
        "success": True,
        "latest_version": "0.6.3",
        "current_version": current_version,
        "has_update": not bool(current_version),
        "asset_name": "tela-windows-x86_64-cu134.zip",
        "download_url": "https://example.com/tela-windows-x86_64-cu134.zip",
        "checked_at": _time.strftime("%Y-%m-%d %H:%M:%S", _time.localtime()),
    })


def test_overview_recalculates_stale_has_update(tmp_path, monkeypatch):
    config_manager = TelaConfigManager(str(tmp_path))
    _seed_cached_release(config_manager)
    monkeypatch.setattr(tela_locator, "resolve_tela_exe", lambda cfg: tmp_path / "bin" / "tela.exe")
    monkeypatch.setattr(tela_locator, "get_tela_version", lambda exe: {"version": "0.6.3", "raw": "tela 0.6.3"})

    domain = TelaDomain(settings_manager=None, config_manager=config_manager)
    overview = domain.tela_get_overview()

    assert overview["installed"] is True
    assert overview["version"] == "0.6.3"
    assert overview["update"]["has_update"] is False
    assert domain.tela_check_update(force=False)["has_update"] is False


def test_install_status_done_refreshes_cached_update(tmp_path, monkeypatch):
    config_manager = TelaConfigManager(str(tmp_path))
    _seed_cached_release(config_manager)
    monkeypatch.setattr(tela_locator, "resolve_tela_exe", lambda cfg: tmp_path / "bin" / "tela.exe")
    monkeypatch.setattr(tela_locator, "get_tela_version", lambda exe: {"version": "0.6.3", "raw": "tela 0.6.3"})

    domain = TelaDomain(settings_manager=None, config_manager=config_manager)
    monkeypatch.setattr(domain._installer, "get_status", lambda: {"state": "done", "percentage": 100})

    assert domain.tela_get_install_status()["state"] == "done"
    cached = config_manager.load_config()["update"]["last_result"]
    assert cached["current_version"] == "0.6.3"
    assert cached["has_update"] is False


def test_older_installed_version_keeps_has_update_true(tmp_path, monkeypatch):
    config_manager = TelaConfigManager(str(tmp_path))
    _seed_cached_release(config_manager, current_version="0.6.3")
    monkeypatch.setattr(tela_locator, "resolve_tela_exe", lambda cfg: tmp_path / "bin" / "tela.exe")
    monkeypatch.setattr(tela_locator, "get_tela_version", lambda exe: {"version": "0.5.26", "raw": "tela 0.5.26"})

    domain = TelaDomain(settings_manager=None, config_manager=config_manager)
    assert domain.tela_get_overview()["update"]["has_update"] is True
