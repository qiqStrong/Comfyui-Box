"""
应用设置与维护领域 API（bridge/domains/system_domain.py）

层级：Api（组合根）← routes 路由 Mixin → 领域模块 → 能力组（方法）
单一维度：按业务能力归属划分。

能力组：
- 自动更新：check_for_update / download_update / ... / clear_download_cache
- 模块显示配置：get_module_config / save_module_config / reset_module_config
- 系统代理与设置：get_system_proxy / get_settings / update_settings / reset_settings
- 镜像测速：github/pypi mirror 相关
- 缓存：get_cache_stats / get_cache_types / clear_cache / clear_all_caches
- 翻译与版本设置：translate_* / get_translation_settings / get_version_settings
- 用户数据与作用域：userdata_* / scope_* / manifest_* / onboarding_*
"""

import json
import threading
import time
from pathlib import Path
from typing import Dict, Optional

_commit_time_cache: Dict[str, dict] = {}
_COMMIT_TIME_CACHE_TTL = 3600

from backend.src.utils.logger import app_logger as logger


class SystemDomain:
    def __init__(
        self,
        *,
        cache_service,
        module_config_manager,
        settings_manager,
        system_proxy_manager,
        update_controller,
        window_domain,
        environment_controller=None,
        gallery_controller=None,
        prompt_library_controller=None,
        workflow_controller=None,
    ):
        self._cache_service = cache_service
        self._module_config_manager = module_config_manager
        self._settings_manager = settings_manager
        self._system_proxy_manager = system_proxy_manager
        self._update_controller = update_controller
        self._window_domain = window_domain
        self._environment_controller = environment_controller
        self._gallery_controller = gallery_controller
        self._prompt_library_controller = prompt_library_controller
        self._workflow_controller = workflow_controller
        self._window = None
        self._restart_requested = False

    def _set_window(self, window):
        """注入主窗口引用（供重启等操作使用）。"""
        self._window = window

    def check_for_update(self) -> Dict:
        """
        检查更新
        
        Returns:
            {
                "success": bool,
                "has_update": bool,
                "current_version": str,
                "latest_version": str,
                "download_url": str,
                "release_notes": str,
                "published_at": str,
                "file_size": int,
                "error": str  # 可选
            }
        """
        return self._update_controller.check_for_update()

    def download_update(self) -> Dict:
        """
        下载更新
        
        Returns:
            {
                "success": bool,
                "zip_path": str,
                "error": str  # 可选
            }
        """
        return self._update_controller.download_update()

    def start_background_download(self) -> Dict:
        """
        启动后台下载更新包，立即返回
        
        Returns:
            {
                "success": bool,
                "state": str,
                "error": str  # 可选
            }
        """
        return self._update_controller.start_background_download()

    def get_download_status(self) -> Dict:
        """
        获取后台下载状态（供前端轮询）
        
        Returns:
            {
                "success": bool,
                "state": str,
                "downloaded": int,
                "total": int,
                "percentage": int,
                "speed_bps": int,
                "eta_seconds": int | None,
                "error": str | None
            }
        """
        return self._update_controller.get_download_status()

    def get_download_progress(self) -> Dict:
        """
        获取下载进度
        
        Returns:
            {
                "downloaded": int,
                "total": int,
                "percentage": int
            }
        """
        return self._update_controller.get_download_progress()

    def apply_update(self) -> Dict:
        """
        应用更新
        
        Returns:
            {
                "success": bool,
                "message": str
            }
        """
        return self._update_controller.apply_update()

    def cancel_download(self) -> Dict:
        """
        取消下载
        
        Returns:
            {
                "success": bool,
                "message": str
            }
        """
        return self._update_controller.cancel_download()

    def check_local_update(self) -> Dict:
        """
        检查本地是否已有可用的更新包
        
        Returns:
            {
                "success": bool,
                "has_local_file": bool,
                "hash_match": bool,
                "file_path": str,
                "file_size": int,
                "partial_download": {
                    "has_partial": bool,
                    "downloaded_size": int,
                    "total_size": int,
                    "percentage": int
                },
                "error": str  # 可选
            }
        """
        return self._update_controller.check_local_update()

    def clear_download_cache(self) -> Dict:
        """
        清理下载缓存
        
        Returns:
            {
                "success": bool,
                "message": str
            }
        """
        return self._update_controller.clear_download_cache()

    def get_module_config(self):
        """
        获取模块配置
        
        Returns:
            dict: 模块配置对象
        """
        try:
            manager = self._module_config_manager
            config = manager.load_config()
            
            # 确保返回有效的配置对象
            if config is None:
                logger.warning("[API] get_module_config 返回 None，使用默认配置")
                # 返回默认配置结构
                return {
                    "modules": {
                        "home": {"enabled": True, "order": 0},
                        "core": {"enabled": True, "order": 1},
                        "plugins": {"enabled": True, "order": 2},
                        "terminal": {"enabled": True, "order": 3},
                        "settings": {"enabled": True, "order": 4}
                    }
                }
            
            logger.debug(f"[API] get_module_config 成功，模块数量: {len(config.get('modules', {}))}")
            return config
            
        except Exception as e:
            logger.error(f"[API] get_module_config 异常: {e}")
            import traceback
            traceback.print_exc()
            
            # 返回默认配置
            return {
                "modules": {
                    "home": {"enabled": True, "order": 0},
                    "core": {"enabled": True, "order": 1},
                    "plugins": {"enabled": True, "order": 2},
                    "terminal": {"enabled": True, "order": 3},
                    "settings": {"enabled": True, "order": 4}
                }
            }

    def save_module_config(self, config):
        """
        保存模块配置
        
        Args:
            config: 模块配置对象
            
        Returns:
            bool: 保存是否成功
        """
        return self._module_config_manager.save_config(config)

    def reset_module_config(self):
        """
        重置模块配置为默认值
        
        Returns:
            dict: 重置后的完整配置，失败时返回 None
        """
        success = self._module_config_manager.reset_config()
        if success:
            return self._module_config_manager.load_config()
        return None

    def get_system_proxy(self):
        """
        获取系统代理配置
        
        Returns:
            dict: {
                "success": bool,
                "message": str (可选),
                "enabled": bool,
                "host": str,
                "port": str
            }
        """
        return self._system_proxy_manager.get_system_proxy()

    def get_settings(self):
        """
        获取系统设置
        
        Returns:
            dict: {
                "success": bool,
                "settings": dict
            }
        """
        return self._settings_manager.get_settings()

    def reset_settings(self):
        """
        重置系统设置为默认值
        
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._settings_manager.reset_settings()

    def get_github_mirror_settings(self):
        """
        获取 GitHub 镜像设置和状态
        
        Returns:
            dict: {
                "success": bool,
                "settings": dict (包含 statusText, currentPreset, isTesting, testResults)
            }
        """
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            return {
                "success": True,
                "settings": github_mirror_manager.get_settings()
            }
        except Exception as e:
            logger.error(f"[API] 获取 GitHub 镜像设置失败: {e}")
            return {"success": False, "message": str(e), "settings": {}}

    def update_github_mirror_settings(self, updates):
        """
        更新 GitHub 镜像设置
        
        Args:
            updates: 要更新的设置项
            
        Returns:
            dict: {"success": bool, "message": str}
        """
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            github_mirror_manager.update_settings(updates)
            return {"success": True, "message": "镜像设置已更新"}
        except Exception as e:
            logger.error(f"[API] 更新 GitHub 镜像设置失败: {e}")
            return {"success": False, "message": str(e)}

    def start_github_mirror_speed_test(self):
        """
        开始 GitHub 镜像测速
        
        Returns:
            dict: {"success": bool, "message": str}
        """
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            return github_mirror_manager.start_speed_test()
        except Exception as e:
            logger.error(f"[API] 开始镜像测速失败: {e}")
            return {"success": False, "message": str(e)}

    def get_github_mirror_speed_test_status(self):
        """
        获取镜像测速进度和结果
        
        Returns:
            dict: {
                "success": bool,
                "isRunning": bool,
                "progress": list,
                "results": dict
            }
        """
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            status = github_mirror_manager.get_speed_test_status()
            return {"success": True, **status}
        except Exception as e:
            logger.error(f"[API] 获取测速状态失败: {e}")
            return {"success": False, "message": str(e)}

    def get_github_mirror_presets(self):
        """
        获取所有镜像预设方案
        
        Returns:
            dict: {"success": bool, "presets": dict}
        """
        try:
            from backend.src.utils.github_mirror import MIRROR_PRESETS
            presets = {}
            for key, value in MIRROR_PRESETS.items():
                presets[key] = {
                    "name": value["name"],
                    "description": value["description"],
                    "github": value.get("github"),
                    "raw": value.get("raw"),
                    "release": value.get("release"),
                }
            return {"success": True, "presets": presets}
        except Exception as e:
            logger.error(f"[API] 获取镜像预设失败: {e}")
            return {"success": False, "message": str(e), "presets": {}}

    def get_pypi_mirror_settings(self):
        """
        获取 PyPI 镜像设置和状态

        Returns:
            dict: {
                "success": bool,
                "settings": dict (包含 statusText, currentSource, isTesting, testResults)
            }
        """
        try:
            from backend.src.utils.pypi_mirror import pypi_mirror_manager
            return {
                "success": True,
                "settings": pypi_mirror_manager.get_settings()
            }
        except Exception as e:
            logger.error(f"[API] 获取 PyPI 镜像设置失败: {e}")
            return {"success": False, "message": str(e), "settings": {}}

    def update_pypi_mirror_settings(self, updates):
        """
        更新 PyPI 镜像设置

        Args:
            updates: 要更新的设置项

        Returns:
            dict: {"success": bool, "message": str}
        """
        try:
            from backend.src.utils.pypi_mirror import pypi_mirror_manager
            pypi_mirror_manager.update_settings(updates)
            return {"success": True, "message": "PyPI 镜像设置已更新"}
        except Exception as e:
            logger.error(f"[API] 更新 PyPI 镜像设置失败: {e}")
            return {"success": False, "message": str(e)}

    def start_pypi_mirror_speed_test(self):
        """
        开始 PyPI 镜像测速

        Returns:
            dict: {"success": bool, "message": str}
        """
        try:
            from backend.src.utils.pypi_mirror import pypi_mirror_manager
            return pypi_mirror_manager.start_speed_test()
        except Exception as e:
            logger.error(f"[API] 开始 PyPI 镜像测速失败: {e}")
            return {"success": False, "message": str(e)}

    def get_pypi_mirror_speed_test_status(self):
        """
        获取 PyPI 镜像测速进度和结果

        Returns:
            dict: {
                "success": bool,
                "isRunning": bool,
                "progress": list,
                "results": dict
            }
        """
        try:
            from backend.src.utils.pypi_mirror import pypi_mirror_manager
            status = pypi_mirror_manager.get_speed_test_status()
            return {"success": True, **status}
        except Exception as e:
            logger.error(f"[API] 获取 PyPI 测速状态失败: {e}")
            return {"success": False, "message": str(e)}

    def get_cache_stats(self):
        """
        获取所有缓存的统计信息
        
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "caches": [
                        {
                            "type": str,
                            "name": str,
                            "description": str,
                            "size_bytes": int,
                            "size_formatted": str,
                            "file_count": int,
                            "last_updated": str (ISO格式)
                        }
                    ],
                    "total_size_bytes": int,
                    "total_size_formatted": str,
                    "total_file_count": int
                }
            }
        """
        try:
            stats = self._cache_service.get_all_cache_stats()
            return {
                "success": True,
                "data": stats
            }
        except Exception as e:
            logger.error(f"[API] 获取缓存统计失败: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def get_cache_types(self):
        """
        获取所有缓存类型信息
        
        Returns:
            dict: {
                "success": bool,
                "data": [
                    {
                        "type": str,
                        "name": str,
                        "description": str
                    }
                ]
            }
        """
        try:
            types = self._cache_service.get_cache_types()
            return {
                "success": True,
                "data": types
            }
        except Exception as e:
            logger.error(f"[API] 获取缓存类型失败: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def clear_cache(self, cache_type: str):
        """
        清理指定类型的缓存
        
        Args:
            cache_type: 缓存类型 (version/translation/plugin/update/marketplace)
            
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "type": str,
                    "name": str,
                    "cleared_size": int,
                    "cleared_files": int
                },
                "error": str (可选)
            }
        """
        try:
            from backend.src.core.cache import CacheType
            
            cache_type_enum = CacheType(cache_type)
            result = self._cache_service.clear_cache(cache_type_enum)
            
            return {
                "success": result.get("success", False),
                "data": result,
                "error": result.get("error")
            }
        except ValueError:
            return {
                "success": False,
                "error": f"无效的缓存类型: {cache_type}"
            }
        except Exception as e:
            logger.error(f"[API] 清理缓存失败: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def clear_all_caches(self):
        """
        清理所有缓存
        
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "results": [...],
                    "total_cleared_size": int,
                    "total_cleared_size_formatted": str,
                    "total_cleared_files": int
                }
            }
        """
        try:
            result = self._cache_service.clear_all_caches()
            return {
                "success": result.get("success", False),
                "data": result
            }
        except Exception as e:
            logger.error(f"[API] 清理所有缓存失败: {str(e)}")
            return {
                "success": False,
                "error": str(e)
            }

    def translate_text(self, text: str, provider: str = None, llm_config_id: str = None, target_lang: str = None):
        """
        翻译文本
        
        Args:
            text: 要翻译的文本
            provider: 翻译提供商（"google"、"baidu" 或 "llm"），默认使用设置中的值
            llm_config_id: LLM配置ID（provider为"llm"时使用）
            target_lang: 目标语言，默认使用设置中的值
            
        Returns:
            dict: {
                "success": bool,
                "translated_text": str,
                "provider": str,
                "cached": bool,
                "error_message": str (可选)
            }
        """
        try:
            from backend.src.core.translation import TranslationManager
            
            manager = TranslationManager(self._settings_manager)
            result = manager.translate(
                text=text,
                provider=provider,
                llm_config_id=llm_config_id,
                target_lang=target_lang,
            )
            
            return result.to_dict()
            
        except Exception as e:
            logger.error(f"[API] 翻译失败: {e}")
            return {
                "success": False,
                "error_message": str(e)
            }

    def get_translation_settings(self):
        """
        获取翻译设置
        
        Returns:
            dict: {
                "success": bool,
                "settings": {
                    "provider": str,
                    "llmConfigId": str,
                    "sourceLanguage": str,
                    "targetLanguage": str
                }
            }
        """
        return self._settings_manager.get_translation_settings()

    def update_translation_settings(self, settings: dict):
        """
        更新翻译设置
        
        Args:
            settings: 翻译设置
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "settings": dict
            }
        """
        return self._settings_manager.update_translation_settings(settings)

    def translate_batch(self, items: list, provider: str = None, llm_config_id: str = None, target_lang: str = None):
        """
        批量翻译多条文本
        
        Args:
            items: 要翻译的条目列表，格式为 [{"id": "xxx", "text": "xxx"}, ...]
            provider: 翻译提供商（"google"、"baidu" 或 "llm"），默认使用设置中的值
            llm_config_id: LLM配置ID（provider为"llm"时使用）
            target_lang: 目标语言，默认使用设置中的值
            
        Returns:
            dict: {
                "success": bool,
                "results": [{"id": str, "translated": str, "success": bool}, ...],
                "provider": str,
                "target_lang": str
            }
        """
        try:
            from backend.src.core.translation import TranslationManager
            
            manager = TranslationManager(self._settings_manager)
            return manager.translate_batch(
                items=items,
                provider=provider,
                llm_config_id=llm_config_id,
                target_lang=target_lang,
            )
            
        except Exception as e:
            logger.error(f"[API] 批量翻译失败: {e}")
            return {
                "success": False,
                "error": str(e),
                "results": [],
            }

    def clear_translation_cache(self):
        """
        清除翻译缓存
        
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "deleted_count": int
            }
        """
        try:
            from backend.src.core.translation import TranslationManager
            
            manager = TranslationManager(self._settings_manager)
            return manager.clear_cache()
            
        except Exception as e:
            logger.error(f"[API] 清除翻译缓存失败: {e}")
            return {
                "success": False,
                "message": str(e)
            }

    def get_translation_cache_stats(self):
        """
        获取翻译缓存统计信息
        
        Returns:
            dict: 缓存统计信息
        """
        try:
            from backend.src.core.translation import TranslationManager
            
            manager = TranslationManager(self._settings_manager)
            return manager.get_cache_stats()
            
        except Exception as e:
            logger.error(f"[API] 获取缓存统计失败: {e}")
            return {
                "error": str(e)
            }

    def get_baidu_usage(self):
        """
        获取百度翻译本月用量（本机统计）与免费额度估算
        
        Returns:
            dict: {
                "success": bool,
                "month": str,
                "usedChars": int,
                "requests": int,
                "plan": str,
                "planLabel": str,
                "quotaChars": int,
                "remainingChars": int,
                "configured": bool,
                "authMode": str,
                "consoleUrl": str,
                "apiKeyUrl": str,
                "note": str
            }
        """
        try:
            from backend.src.core.translation import TranslationManager

            manager = TranslationManager(self._settings_manager)
            return manager.get_baidu_usage()
        except Exception as e:
            logger.error(f"[API] 获取百度翻译用量失败: {e}")
            return {
                "success": False,
                "error": str(e),
            }

    def get_version_settings(self):
        """
        获取版本设置
        
        Returns:
            dict: {
                "success": bool,
                "settings": {
                    "autoTranslateChangelog": bool
                }
            }
        """
        return self._settings_manager.get_version_settings()

    def update_version_settings(self, settings: dict):
        """
        更新版本设置
        
        Args:
            settings: 版本设置
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "settings": dict
            }
        """
        return self._settings_manager.update_version_settings(settings)

    def userdata_get_status(self) -> dict:
        """获取用户数据目录状态（根目录、来源、计数、旧数据检测）。"""
        from backend.src.core.userdata import get_userdata_status
        return get_userdata_status()

    def userdata_initialize(self, root: str = None) -> dict:
        """
        首启初始化用户数据目录。

        Args:
            root: 自定义目录绝对路径；为空使用默认目录
        """
        from backend.src.core.userdata import initialize_user_data
        try:
            return initialize_user_data(root=root)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("[用户数据] 初始化失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def scope_get_matrix(self) -> dict:
        """获取设置页统一矩阵：数据类别 × 环境根，含当前绑定与物理路径。"""
        from backend.src.core.scope import get_scope_matrix
        try:
            return get_scope_matrix()
        except Exception as exc:
            logger.error("[scope] 获取矩阵失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def scope_preview_change(
        self, category: str, mode: str, root_id: str = None, space_id: str = None
    ) -> dict:
        """切换前影响面预览（不落盘、不迁移）。"""
        from backend.src.core.scope import preview_scope_change
        try:
            return preview_scope_change(category, mode, root_id=root_id, space_id=space_id)
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def scope_get_epoch(self, category: str = None, root_id: str = None) -> dict:
        """查询 scope 版本号（前端用于缓存失效判断）。"""
        from backend.src.core.scope import CATEGORY_SPECS, get_scope_epoch
        try:
            if category:
                return {"success": True, "category": category, "epoch": get_scope_epoch(category, root_id)}
            return {
                "success": True,
                "epochs": {key: get_scope_epoch(key, root_id) for key in CATEGORY_SPECS},
            }
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def manifest_export(self) -> dict:
        """导出索引快照（不含密钥/API Key/环境变量值）。"""
        from backend.src.core.manifest import export_manifest
        try:
            manifest = export_manifest()
            return {
                "success": True,
                "manifest": manifest,
                "json": json.dumps(manifest, ensure_ascii=False, indent=2),
                "suggested_filename": f"comfyui-box-manifest-{manifest.get('app_version', 'unknown')}.json",
            }
        except Exception as exc:
            logger.error("[manifest] 导出失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def manifest_preview_import(self, content: str) -> dict:
        """导入前校验与影响预览。"""
        from backend.src.core.manifest import preview_import
        try:
            data = json.loads(content) if isinstance(content, str) else content
            return preview_import(data)
        except ValueError as exc:
            return {"success": False, "error": f"JSON 解析失败: {exc}"}
        except Exception as exc:
            logger.error("[manifest] 预览失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def manifest_import(self, content: str, options: dict = None) -> dict:
        """
        导入索引：校验 → 预览 → 备份 → 原子应用 → 失败回滚。

        options: overwrite / update_pointer / selected_space_ids / selected_root_ids / selected_package_ids
        """
        from backend.src.core.manifest import import_manifest
        try:
            data = json.loads(content) if isinstance(content, str) else content
            return import_manifest(data, options or {})
        except ValueError as exc:
            return {"success": False, "error": f"JSON 解析失败: {exc}"}
        except Exception as exc:
            logger.error("[manifest] 导入失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def onboarding_get_state(self) -> dict:
        """首启/指针失效状态。"""
        from backend.src.core.manifest import get_onboarding_state
        try:
            return get_onboarding_state()
        except Exception as exc:
            return {"success": False, "error": str(exc)}

    def userdata_set_root(self, root: str, copy_current: bool = False) -> dict:
        """更改用户数据目录（写机器级指针；可选复制当前数据）。"""
        from backend.src.core.userdata import set_user_data_root
        try:
            return set_user_data_root(root, copy_current=bool(copy_current))
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("[用户数据] 更改目录失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def userdata_set_runtime_dir(self, path: str = "") -> dict:
        """
        设置运行数据目录（日志/缓存/WebView2 的父目录），重启后生效。

        Args:
            path: 绝对路径；空字符串恢复默认（项目相对路径）
        """
        from backend.src.core.userdata import set_runtime_data_root
        try:
            return set_runtime_data_root(path)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("[用户数据] 更改运行数据目录失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def userdata_inspect_root(self, path: str) -> dict:
        """检查目标目录是否已有业务数据（“仅切换”前的覆盖策略确认）。"""
        from backend.src.core.userdata import inspect_user_data_root
        try:
            return inspect_user_data_root(path)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("[用户数据] 检查目录失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def userdata_start_migration(self, source_root: str, target_root: str = None) -> dict:
        """启动旧数据迁移（后台任务，源目录只读）。"""
        from backend.src.core.userdata import start_migration
        try:
            return start_migration(source_root, target_root)
        except Exception as exc:
            logger.error("[用户数据] 启动迁移失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def userdata_migration_status(self) -> dict:
        """查询迁移进度与结果。"""
        from backend.src.core.userdata import get_migration_status
        return get_migration_status()

    def userdata_clean_cache(self, scopes: list = None) -> dict:
        """清理缓存/日志（可安全删除，下次启动自动重建）。"""
        from backend.src.core.userdata import clean_cache_and_logs
        return clean_cache_and_logs(scopes)

    def userdata_wipe_business(self) -> dict:
        """
        请求清空业务数据（资产/提示词/工作流/对话/密钥/配置/备份）。

        实际删除在下一次启动时执行，避免运行时句柄导致删除失败或数据回写。
        """
        from backend.src.core.userdata import request_business_wipe
        return request_business_wipe()

    def userdata_open_folder(self, path: str = None) -> dict:
        """在资源管理器中打开用户数据目录。"""
        import os
        from backend.src.utils.paths import get_user_data_root
        target = path or str(get_user_data_root())
        try:
            os.startfile(target)
            return {"success": True, "path": target}
        except Exception as exc:
            logger.warning("[用户数据] 打开目录失败: %s", exc)
            return {"success": False, "error": str(exc)}

    def update_settings(self, updates):
        """
        更新系统设置
        
        Args:
            updates: 要更新的设置
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "settings": dict (可选)
            }
        """
        result = self._settings_manager.update_settings(updates)
        
        # 如果更新成功，处理需要立即生效的设置
        if result.get('success'):
            # 如果更新了日志级别，立即生效
            if 'logging' in updates and 'level' in updates.get('logging', {}):
                new_level = updates['logging']['level']
                self._apply_log_level(new_level)

            # 如果更新了单文件大小上限，立即应用到正在运行的日志处理器
            if 'logging' in updates and 'maxFileSize' in updates.get('logging', {}):
                try:
                    from backend.src.utils.log_manager import apply_max_file_size
                    new_max_size = int(updates['logging']['maxFileSize'])
                    apply_max_file_size(new_max_size)
                    logger.info(f"[API] 日志单文件上限已更新为 {new_max_size} 字节（立即生效）")
                except Exception as log_size_exc:
                    logger.warning(f"[API] 应用日志单文件上限失败: {log_size_exc}")

            # 如果更新了窗口大小，重置最大化状态
            if 'appearance' in updates:
                if 'windowSize' in updates['appearance']:
                    logger.debug("[API] 检测到窗口大小更新，重置最大化状态")
                    self._window_domain._on_window_size_setting_changed()
        
        return result

    def get_github_releases(self, owner: str = "qiqStrong", repo: str = "Comfyui-Box", per_page: int = 3):
        """
        获取 GitHub 仓库的 Releases 列表（通过镜像代理）
        
        Args:
            owner: 仓库所有者
            repo: 仓库名称
            per_page: 每页数量
            
        Returns:
            dict: {
                "success": bool,
                "releases": [
                    {
                        "id": int,
                        "tag_name": str,
                        "name": str,
                        "body": str,
                        "published_at": str,
                        "html_url": str,
                        "prerelease": bool
                    }
                ]
            }
        """
        cache_key = f"releases:{owner}/{repo}/{per_page}"
        cached = _commit_time_cache.get(cache_key)
        if cached and time.time() - cached["ts"] < _COMMIT_TIME_CACHE_TTL:
            return cached["result"]
        
        try:
            import requests
            
            url = f"https://api.github.com/repos/{owner}/{repo}/releases"
            headers = {
                "User-Agent": "Comfyui-Box/1.0",
                "Accept": "application/vnd.github.v3+json"
            }
            
            if self._settings_manager:
                token = self._settings_manager.get_github_api_token()
                if token:
                    headers["Authorization"] = f"token {token}"
            
            verify_ssl = True
            try:
                from backend.src.utils.github_mirror import github_mirror_manager
                if github_mirror_manager.is_enabled():
                    mirror_url, mirror_headers = github_mirror_manager.transform_url(url, "api")
                    url = mirror_url
                    headers.update(mirror_headers)
                    settings = github_mirror_manager._load_settings()
                    verify_ssl = settings.get("verifySSL", True)
                    logger.dev(f"[API] 使用 API 镜像源获取 Releases, verify_ssl={verify_ssl}")
            except Exception as e:
                logger.dev(f"[API] 获取镜像设置失败: {e}")
            
            proxies = self._get_requests_proxies()
            
            response = requests.get(
                url,
                headers=headers,
                params={"per_page": per_page},
                timeout=15,
                verify=verify_ssl,
                proxies=proxies
            )
            response.raise_for_status()
            
            releases = response.json()
            releases = [r for r in releases if not r.get("draft", False)]
            
            result = {
                "success": True,
                "releases": releases
            }
            _commit_time_cache[cache_key] = {"result": result, "ts": time.time()}
            return result
        except Exception as e:
            logger.error(f"[API] 获取 GitHub Releases 失败: {e}")
            return {"success": False, "message": str(e), "releases": []}

    def get_last_commit_time(self, owner: str, repo: str, branch: str = "main"):
        """
        获取 GitHub 仓库最后一次提交时间
        
        优先从本地 custom_nodes 读取 git log（零网络开销），
        失败则通过 GitHub API 获取并缓存 1 小时。
        
        Args:
            owner: 仓库所有者
            repo: 仓库名称
            branch: 分支名称
            
        Returns:
            dict: {
                "success": bool,
                "commit_date": str (ISO 格式),
                "commit_sha": str,
                "message": str
            }
        """
        cache_key = f"{owner}/{repo}/{branch}"
        
        cached = _commit_time_cache.get(cache_key)
        if cached and time.time() - cached["ts"] < _COMMIT_TIME_CACHE_TTL:
            return cached["result"]
        
        local_result = self._get_commit_time_from_local_repo(owner, repo, branch)
        if local_result and local_result.get("success"):
            _commit_time_cache[cache_key] = {"result": local_result, "ts": time.time()}
            return local_result
        
        try:
            result = self._get_commit_time_from_api(owner, repo, branch)
            if result.get("success"):
                _commit_time_cache[cache_key] = {"result": result, "ts": time.time()}
            return result
        except Exception as e:
            logger.error(f"[API] 获取最后提交时间失败: {e}")
            return {"success": False, "message": str(e)}

    def scope_set(self, category: str, mode: str, root_id: str = None, space_id: str = None) -> dict:
        """
        设置某类数据在指定根上的 scope 绑定。

        只写注册表并递增 scopeEpoch；不迁移数据。随后刷新依赖路径的缓存。
        """
        from backend.src.core.scope import set_scope
        try:
            resolved = set_scope(category, mode, root_id=root_id, space_id=space_id)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("[scope] 设置失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

        self._invalidate_scope_caches()
        return {
            "success": True,
            "resolved": resolved,
            "matrix": self.scope_get_matrix(),
            "note": "已切换读取路径，未迁移任何旧数据；原目录内容保持原位。",
        }

    def onboarding_relocate(self, root: str) -> dict:
        """指针失效时重新定位用户数据根（不复制、不删除数据）。"""
        from backend.src.core.userdata import set_user_data_root
        try:
            result = set_user_data_root(root, copy_current=False)
            result["onboarding"] = self.onboarding_get_state()
            return result
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:
            logger.error("[onboarding] 重新定位失败: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc)}

    def userdata_restart_app(self) -> dict:
        """重启应用（已在运行状态变更数据目录/清理后使用）。"""
        self._restart_requested = True

        def _destroy() -> None:
            try:
                if self._window:
                    self._window.destroy()
            except Exception as exc:
                logger.warning("[用户数据] 关闭窗口失败: %s", exc)

        threading.Timer(0.5, _destroy).start()
        return {"success": True, "message": "应用正在重启"}

    def _apply_log_level(self, level: str):
        """
        应用日志级别更改（立即生效，无需重启）
        
        Args:
            level: 日志级别 (DEBUG/INFO/DEV/WARNING/ERROR)
        """
        try:
            import logging
            from backend.src.utils.logger import DEV_LEVEL
            
            # 获取日志记录器
            logger_instance = logging.getLogger("Comfyui-Box")
            
            # 将级别字符串转换为日志级别值
            level_value = {
                "DEBUG": logging.DEBUG,      # 10
                "INFO": logging.INFO,        # 20
                "DEV": DEV_LEVEL,            # 25
                "WARNING": logging.WARNING,  # 30
                "ERROR": logging.ERROR       # 40
            }.get(level.upper(), logging.INFO)
            
            # 更新日志记录器级别
            logger_instance.setLevel(level_value)
            
            # 更新所有处理器的级别
            for handler in logger_instance.handlers:
                handler.setLevel(level_value)
            
            logger.info(f"[API] 日志级别已更改为: {level}（立即生效，无需重启）")
            
        except Exception as e:
            logger.error(f"[API] 更改日志级别失败: {str(e)}")

    def _get_requests_proxies(self) -> Optional[Dict]:
        try:
            result = self._settings_manager.get_settings()
            if not result.get("success"):
                return None
            settings = result.get("settings", {})
            proxy = settings.get("proxy", {})
            if not proxy.get("enabled"):
                return None
            host = proxy.get("host", "").strip()
            port = proxy.get("port", "").strip()
            if not host or not port:
                return None
            proxy_url = f"http://{host}:{port}"
            logger.dev(f"[API] 使用代理: {proxy_url}")
            return {"http": proxy_url, "https": proxy_url}
        except Exception as e:
            logger.dev(f"[API] 获取代理配置失败: {e}")
            return None

    def _get_commit_time_from_local_repo(self, owner: str, repo: str, branch: str = "main") -> Optional[dict]:
        """
        从本地 custom_nodes 目录读取仓库最后提交时间（不走网络）
        
        Returns:
            dict or None: 成功返回 {"success": True, "commit_date": ..., "commit_sha": ...}，失败返回 None
        """
        try:
            current_env = self._environment_controller.manager.get_current_environment()
            if not current_env:
                return None
            
            comfyui_path = Path(current_env.config.general.comfyui_path)
            plugin_dir = comfyui_path / "custom_nodes" / repo
            
            if not plugin_dir.exists() or not (plugin_dir / ".git").exists():
                return None
            
            git_path = None
            try:
                from backend.src.utils.git_config import get_git_executable
                git_path = get_git_executable()
            except Exception:
                pass
            
            import subprocess, os, platform
            
            cmd_args = [git_path or "git", "-c", "safe.directory=*",
                        "log", "-1", f"--format=%aI|%h", f"origin/{branch}"]
            
            creation_flags = subprocess.CREATE_NO_WINDOW if platform.system() == "Windows" else 0
            
            result = subprocess.run(
                cmd_args,
                cwd=str(plugin_dir),
                capture_output=True, text=True, timeout=10,
                encoding="utf-8", errors="replace",
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
                creationflags=creation_flags,
            )
            
            if result.returncode != 0 or not result.stdout.strip():
                logger.dev(f"[API] 本地 git log 失败: {result.stderr.strip()[:100]}")
                return None
            
            parts = result.stdout.strip().split("|", 1)
            commit_date = parts[0]
            commit_sha = parts[1] if len(parts) > 1 else ""
            
            return {
                "success": True,
                "commit_date": commit_date,
                "commit_sha": commit_sha,
            }
        except Exception as e:
            logger.dev(f"[API] 本地读取提交时间异常: {e}")
            return None

    def _get_commit_time_from_api(self, owner: str, repo: str, branch: str = "main") -> dict:
        """通过 GitHub API 获取最后提交时间"""
        import requests
        
        url = f"https://api.github.com/repos/{owner}/{repo}/commits/{branch}"
        headers = {
            "User-Agent": "Comfyui-Box/1.0",
            "Accept": "application/vnd.github.v3+json"
        }
        
        if self._settings_manager:
            token = self._settings_manager.get_github_api_token()
            if token:
                headers["Authorization"] = f"token {token}"
        
        verify_ssl = True
        try:
            from backend.src.utils.github_mirror import github_mirror_manager
            if github_mirror_manager.is_enabled():
                mirror_url, mirror_headers = github_mirror_manager.transform_url(url, "api")
                url = mirror_url
                headers.update(mirror_headers)
                settings = github_mirror_manager._load_settings()
                verify_ssl = settings.get("verifySSL", True)
                logger.dev(f"[API] 使用 API 镜像源获取最后提交时间, verify_ssl={verify_ssl}")
        except Exception as e:
            logger.dev(f"[API] 获取镜像设置失败: {e}")
        
        proxies = self._get_requests_proxies()
        
        response = requests.get(
            url,
            headers=headers,
            timeout=15,
            verify=verify_ssl,
            proxies=proxies
        )
        response.raise_for_status()
        
        data = response.json()
        commit_date = data.get("commit", {}).get("committer", {}).get("date", "")
        commit_sha = data.get("sha", "")[:7] if data.get("sha") else ""
        
        return {
            "success": True,
            "commit_date": commit_date,
            "commit_sha": commit_sha
        }

    def _invalidate_scope_caches(self) -> None:
        """scope 变化后失效所有依赖路径的内存缓存。"""
        from backend.src.utils.logger import app_logger as logger_

        try:
            from backend.src.gallery.storage import gallery_storage
            from backend.src.gallery.scanner import gallery_scanner

            gallery_storage.reset_scope()
            gallery_scanner.reset_scope()
        except Exception as exc:
            logger_.warning("[scope] 重置资产库缓存失败: %s", exc)
        try:
            self._gallery_controller.reset_scope()
        except Exception as exc:
            logger_.warning("[scope] 重置资产库控制器失败: %s", exc)
        try:
            self._prompt_library_controller.refresh_scope()
        except Exception as exc:
            logger_.warning("[scope] 重置提示词库缓存失败: %s", exc)
        try:
            self._workflow_controller.reset_initialization()
        except Exception as exc:
            logger_.warning("[scope] 重置工作流缓存失败: %s", exc)
        try:
            from backend.src.core.ai.database import refresh_scope

            refresh_scope()
        except Exception as exc:
            logger_.warning("[scope] 刷新 AI 数据库路径失败: %s", exc)

    def list_system_log_files(self):
        """列出系统运行日志文件（ComfyUI-Box 自身日志）。"""
        from backend.src.utils.log_manager import list_log_files
        return list_log_files("system")

    def read_system_log_file(self, file_path: str = None):
        """读取系统运行日志内容（默认当前日志文件，超长只读尾部）。"""
        from backend.src.utils.log_manager import read_log_file
        return read_log_file("system", file_path)

    def list_comfyui_log_files(self):
        """列出 ComfyUI 终端日志历史文件。"""
        from backend.src.utils.log_manager import list_log_files
        return list_log_files("comfyui")

    def read_comfyui_log_file(self, file_path: str = None):
        """读取 ComfyUI 终端日志内容（默认最新文件，超长只读尾部）。"""
        from backend.src.utils.log_manager import read_log_file
        return read_log_file("comfyui", file_path)

    def cleanup_logs(self):
        """按当前日志设置立即清理过期/超额日志。"""
        from backend.src.utils.log_manager import cleanup_logs as cleanup_all_logs, get_log_settings
        settings = get_log_settings()
        return cleanup_all_logs(
            keep_days=int(settings.get("keepDays", 30)),
            max_files=int(settings.get("maxFiles", 10)),
        )

    def create_log_backup(self):
        """立即备份当前日志为 zip 压缩包。"""
        from backend.src.utils.log_manager import create_log_backup as create_backup, get_log_settings
        settings = get_log_settings()
        return create_backup(keep_count=int(settings.get("backupKeepCount", 10)))

    def list_log_backups(self):
        """列出日志备份压缩包。"""
        from backend.src.utils.log_manager import list_log_backups as list_backups
        return list_backups()

    def delete_log_backup(self, file_path: str):
        """删除指定日志备份压缩包。"""
        from backend.src.utils.log_manager import delete_log_backup as delete_backup
        return delete_backup(file_path)
