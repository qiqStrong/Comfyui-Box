"""
Tela 配置与引擎安装领域 API（bridge/domains/tela_domain.py）

层级：Api（组合根）← routes 路由 Mixin → 领域模块 → 能力组（方法）
单一维度：按业务能力归属划分，承载 tela 引擎的配置与安装管理：
- 概览与体检：tela_get_overview / tela_run_doctor
- 安装与更新：tela_check_update / tela_start_install / tela_get_install_status / tela_cancel_install
- 配置读写：tela_get_config / tela_update_config / tela_reset_config / tela_get_launch_preview
- 模型目录：tela_get_model_roots / tela_add_model_root / tela_update_model_root /
  tela_remove_model_root / tela_reorder_model_roots / tela_discover_model_roots /
  tela_refresh_model_view
"""

import time
from typing import Dict, List, Optional

from backend.src.core.tela import env_builder, tela_locator
from backend.src.core.tela.presets import get_builtin_presets
from backend.src.core.tela.config_manager import TelaConfigManager
from backend.src.core.tela.installer import TelaInstaller, is_newer_version
from backend.src.core.tela.model_roots import TelaModelRootManager
from backend.src.utils.logger import app_logger as logger

UPDATE_CACHE_SECONDS = 3600


class TelaDomain:
    """Tela 引擎配置、安装与模型目录管理领域。"""

    def __init__(
        self,
        *,
        settings_manager,
        environment_controller=None,
        config_manager=None,
        installer=None,
        model_manager=None,
    ):
        self._settings_manager = settings_manager
        self._environment_controller = environment_controller
        self._config_manager = config_manager or TelaConfigManager()
        self._installer = installer or TelaInstaller(settings_manager=settings_manager)
        self._model_manager = model_manager or TelaModelRootManager(
            self._config_manager, environments_provider=self._get_environments
        )

    def _get_environments(self) -> List[Dict]:
        """获取已配置的 ComfyUI 环境列表，供 yaml 模型映射解析复用。"""
        try:
            if self._environment_controller is not None:
                result = self._environment_controller.manager.get_environments()
                return result.get("environments", []) if isinstance(result, dict) else []
        except Exception as error:
            logger.warning(f"[TelaDomain] 获取 ComfyUI 环境列表失败: {error}")
        return []

    def tela_get_overview(self) -> Dict:
        """返回引擎安装状态、GPU 信息、脱敏配置与模型视图状态。"""
        raw_config = self._config_manager.load_config()
        exe = tela_locator.resolve_tela_exe(raw_config)
        version_info = tela_locator.get_tela_version(exe) if exe else {"version": "", "raw": ""}
        install = raw_config.get("install", {})
        install_dir = install.get("install_dir") or str(tela_locator.get_default_install_dir())
        return {
            "success": True,
            "installed": exe is not None,
            "exe_path": str(exe) if exe else "",
            "version": version_info.get("version", ""),
            "version_raw": version_info.get("raw", ""),
            "install_dir": install_dir,
            "default_install_dir": str(tela_locator.get_default_install_dir()),
            "gpu": tela_locator.get_gpu_info(),
            "hardware": tela_locator.get_hardware_info(),
            "config": self._config_manager.get_config_for_frontend(),
            "update": self._sync_update_cache(raw_config),
            "model_view": self._model_manager.get_view_status(),
        }

    def _sync_update_cache(self, raw_config: Optional[Dict] = None) -> Dict:
        """安装状态变化后用当前 exe 版本重算缓存的 has_update，避免显示过期的「有新版本」。"""
        raw_config = raw_config if raw_config is not None else self._config_manager.load_config()
        cached = raw_config.get("update", {}).get("last_result", {})
        if not cached.get("success") or not cached.get("latest_version"):
            return cached
        exe = tela_locator.resolve_tela_exe(raw_config)
        current = tela_locator.get_tela_version(exe).get("version", "") if exe else ""
        latest = str(cached.get("latest_version", ""))
        has_update = is_newer_version(latest, current)
        if cached.get("current_version") == current and cached.get("has_update") == has_update:
            return cached
        refreshed = dict(cached)
        refreshed.update({"current_version": current, "has_update": has_update})
        self._config_manager.set_update_result(refreshed)
        return refreshed

    def tela_check_update(self, force: bool = False) -> Dict:
        """检查 tela 最新 Release；非强制时优先返回 1 小时内的缓存结果。"""
        raw_config = self._config_manager.load_config()
        exe = tela_locator.resolve_tela_exe(raw_config)
        current_version = tela_locator.get_tela_version(exe).get("version", "") if exe else ""
        cached = raw_config.get("update", {}).get("last_result", {})
        if not force and self._is_cache_fresh(cached, current_version):
            return cached
        variant = raw_config.get("install", {}).get("cuda_variant", "auto")
        result = self._installer.check_release(current_version, variant)
        if result.get("success"):
            self._config_manager.set_update_result(result)
        logger.info(f"[TelaDomain] 检查更新: latest={result.get('latest_version', '')}, error={result.get('error', '')}")
        return result

    @staticmethod
    def _is_cache_fresh(cached: Dict, current_version: str) -> bool:
        if not cached or not cached.get("success") or cached.get("current_version") != current_version:
            return False
        checked_at = cached.get("checked_at", "")
        try:
            checked_ts = time.mktime(time.strptime(checked_at, "%Y-%m-%d %H:%M:%S"))
        except (ValueError, OverflowError):
            return False
        return (time.time() - checked_ts) < UPDATE_CACHE_SECONDS

    def tela_start_install(self, version: str, download_url: str, asset_name: str,
                           sha256: str = "") -> Dict:
        """启动 tela 安装/更新任务（后台下载 + 校验 + 覆盖安装）。"""
        raw_config = self._config_manager.load_config()
        install_dir = raw_config.get("install", {}).get("install_dir", "")
        return self._installer.start_install(version, download_url, asset_name, sha256, install_dir)

    def tela_get_install_status(self) -> Dict:
        """查询安装任务进度；安装完成后同步更新缓存。"""
        status = self._installer.get_status()
        if status.get("state") == "done":
            self._sync_update_cache()
        return status

    def tela_cancel_install(self) -> Dict:
        """取消进行中的安装任务。"""
        return self._installer.cancel_install()

    def tela_run_doctor(self) -> Dict:
        """运行 tela doctor --json 体检。"""
        raw_config = self._config_manager.load_config()
        exe = tela_locator.resolve_tela_exe(raw_config)
        if not exe:
            return {"success": False, "error": "尚未安装 tela，请先安装或配置本地 tela 目录", "data": None, "raw": ""}
        return tela_locator.run_doctor(exe)

    def tela_get_config(self) -> Dict:
        """读取脱敏后的 Tela 配置。"""
        return {"success": True, "config": self._config_manager.get_config_for_frontend()}

    def tela_update_config(self, updates: Dict) -> Dict:
        """保存 Tela 配置（含 API Key 加密处理）。"""
        return self._config_manager.apply_updates(updates)

    def tela_reset_config(self) -> Dict:
        """重置 Tela 配置为默认值。"""
        return self._config_manager.reset_to_default()

    def tela_get_launch_preview(self) -> Dict:
        """生成将传给 tela 的环境变量与 serve 参数预览。"""
        raw_config = self._config_manager.load_config()
        model_dir = self._model_manager.effective_model_env_dir()
        has_api_key = bool(raw_config.get("serve", {}).get("api_key_encrypted"))
        preview = env_builder.build_launch_preview(raw_config, model_dir, has_api_key)
        return {"success": True, "model_env_dir": model_dir, **preview}

    def tela_get_engine_presets(self) -> Dict:
        """返回内置引擎预设与用户自定义预设。"""
        gpu = tela_locator.get_gpu_info()
        return {
            "success": True,
            "builtin": get_builtin_presets(gpu),
            "custom": self._config_manager.get_custom_presets(),
        }

    def tela_save_engine_preset(self, name: str, description: str, values: Dict) -> Dict:
        """把当前引擎参数另存为自定义预设（同名更新）。"""
        return self._config_manager.save_engine_preset(name, description, values)

    def tela_delete_engine_preset(self, preset_id: str) -> Dict:
        """删除自定义引擎预设。"""
        return self._config_manager.delete_engine_preset(preset_id)

    def tela_get_model_roots(self) -> Dict:
        """返回模型根列表、yaml 映射来源与合并视图状态。"""
        status = self._model_manager.get_view_status()
        return {
            "success": True,
            "roots": self._model_manager.get_roots(),
            "view": status,
            "yaml_sources": status.get("yaml_sources", []),
            "model_env_dir": self._model_manager.effective_model_env_dir(),
        }

    def tela_add_model_root(self, path: str, label: str = "", writable: bool = False) -> Dict:
        """新增模型根目录。"""
        return self._model_manager.add_root(path, label, writable)

    def tela_update_model_root(self, root_id: str, updates: Dict) -> Dict:
        """更新模型根的标签、启用状态或主目录标记。"""
        return self._model_manager.update_root(root_id, updates)

    def tela_remove_model_root(self, root_id: str) -> Dict:
        """移除模型根目录。"""
        return self._model_manager.remove_root(root_id)

    def tela_reorder_model_roots(self, root_ids: List[str]) -> Dict:
        """重排模型根优先级。"""
        return self._model_manager.reorder_roots(root_ids)

    def tela_discover_model_roots(self) -> Dict:
        """从已配置的 ComfyUI 环境发现可复用的 models 目录与 yaml 映射目录。"""
        candidates = self._model_manager.discover_candidates(self._get_environments())
        return {"success": True, "candidates": candidates}

    def tela_refresh_model_view(self) -> Dict:
        """重建多目录合并视图并返回结果。"""
        result = self._model_manager.refresh_view()
        if result.get("success"):
            result["view"] = self._model_manager.get_view_status()
        return result
