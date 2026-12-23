"""
应用设置与维护路由 Mixin（bridge/routes/system_routes.py）

仅包含单行转发：`return self._system_domain.<同名方法>(...)`。
实现见 bridge/domains/system_domain.py。
"""

from typing import Dict


class SystemRoutes:
    """应用设置与维护前端入口路由。"""

    def check_for_update(self) -> Dict:
        """检查更新"""
        return self._system_domain.check_for_update()

    def download_update(self) -> Dict:
        """下载更新"""
        return self._system_domain.download_update()

    def start_background_download(self) -> Dict:
        """启动后台下载更新包，立即返回"""
        return self._system_domain.start_background_download()

    def get_download_status(self) -> Dict:
        """获取后台下载状态（供前端轮询）"""
        return self._system_domain.get_download_status()

    def get_download_progress(self) -> Dict:
        """获取下载进度"""
        return self._system_domain.get_download_progress()

    def apply_update(self) -> Dict:
        """应用更新"""
        return self._system_domain.apply_update()

    def cancel_download(self) -> Dict:
        """取消下载"""
        return self._system_domain.cancel_download()

    def check_local_update(self) -> Dict:
        """检查本地是否已有可用的更新包"""
        return self._system_domain.check_local_update()

    def clear_download_cache(self) -> Dict:
        """清理下载缓存"""
        return self._system_domain.clear_download_cache()

    def get_module_config(self):
        """获取模块配置"""
        return self._system_domain.get_module_config()

    def save_module_config(self, config):
        """保存模块配置"""
        return self._system_domain.save_module_config(config)

    def reset_module_config(self):
        """重置模块配置为默认值"""
        return self._system_domain.reset_module_config()

    def get_system_proxy(self):
        """获取系统代理配置"""
        return self._system_domain.get_system_proxy()

    def get_settings(self):
        """获取系统设置"""
        return self._system_domain.get_settings()

    def update_settings(self, updates):
        """更新系统设置"""
        return self._system_domain.update_settings(updates)

    def reset_settings(self):
        """重置系统设置为默认值"""
        return self._system_domain.reset_settings()

    def get_github_mirror_settings(self):
        """获取 GitHub 镜像设置和状态"""
        return self._system_domain.get_github_mirror_settings()

    def update_github_mirror_settings(self, updates):
        """更新 GitHub 镜像设置"""
        return self._system_domain.update_github_mirror_settings(updates)

    def start_github_mirror_speed_test(self):
        """开始 GitHub 镜像测速"""
        return self._system_domain.start_github_mirror_speed_test()

    def get_github_mirror_speed_test_status(self):
        """获取镜像测速进度和结果"""
        return self._system_domain.get_github_mirror_speed_test_status()

    def get_github_mirror_presets(self):
        """获取所有镜像预设方案"""
        return self._system_domain.get_github_mirror_presets()

    def get_pypi_mirror_settings(self):
        """获取 PyPI 镜像设置和状态"""
        return self._system_domain.get_pypi_mirror_settings()

    def update_pypi_mirror_settings(self, updates):
        """更新 PyPI 镜像设置"""
        return self._system_domain.update_pypi_mirror_settings(updates)

    def start_pypi_mirror_speed_test(self):
        """开始 PyPI 镜像测速"""
        return self._system_domain.start_pypi_mirror_speed_test()

    def get_pypi_mirror_speed_test_status(self):
        """获取 PyPI 镜像测速进度和结果"""
        return self._system_domain.get_pypi_mirror_speed_test_status()

    def get_github_releases(self, owner: str = "qiqStrong", repo: str = "Comfyui-Box", per_page: int = 3):
        """获取 GitHub 仓库的 Releases 列表（通过镜像代理）"""
        return self._system_domain.get_github_releases(owner, repo, per_page)

    def get_last_commit_time(self, owner: str, repo: str, branch: str = "main"):
        """获取 GitHub 仓库最后一次提交时间"""
        return self._system_domain.get_last_commit_time(owner, repo, branch)

    def get_cache_stats(self):
        """获取所有缓存的统计信息"""
        return self._system_domain.get_cache_stats()

    def get_cache_types(self):
        """获取所有缓存类型信息"""
        return self._system_domain.get_cache_types()

    def clear_cache(self, cache_type: str):
        """清理指定类型的缓存"""
        return self._system_domain.clear_cache(cache_type)

    def clear_all_caches(self):
        """清理所有缓存"""
        return self._system_domain.clear_all_caches()

    def translate_text(self, text: str, provider: str = None, llm_config_id: str = None, target_lang: str = None):
        """翻译文本"""
        return self._system_domain.translate_text(text, provider, llm_config_id, target_lang)

    def get_translation_settings(self):
        """获取翻译设置"""
        return self._system_domain.get_translation_settings()

    def update_translation_settings(self, settings: dict):
        """更新翻译设置"""
        return self._system_domain.update_translation_settings(settings)

    def translate_batch(self, items: list, provider: str = None, llm_config_id: str = None, target_lang: str = None):
        """批量翻译多条文本"""
        return self._system_domain.translate_batch(items, provider, llm_config_id, target_lang)

    def clear_translation_cache(self):
        """清除翻译缓存"""
        return self._system_domain.clear_translation_cache()

    def get_translation_cache_stats(self):
        """获取翻译缓存统计信息"""
        return self._system_domain.get_translation_cache_stats()

    def get_baidu_usage(self):
        """获取百度翻译本月用量（本机统计）与免费额度估算"""
        return self._system_domain.get_baidu_usage()

    def get_version_settings(self):
        """获取版本设置"""
        return self._system_domain.get_version_settings()

    def update_version_settings(self, settings: dict):
        """更新版本设置"""
        return self._system_domain.update_version_settings(settings)

    def userdata_get_status(self) -> dict:
        """获取用户数据目录状态（根目录、来源、计数、旧数据检测）。"""
        return self._system_domain.userdata_get_status()

    def userdata_initialize(self, root: str = None) -> dict:
        """首启初始化用户数据目录。"""
        return self._system_domain.userdata_initialize(root)

    def scope_get_matrix(self) -> dict:
        """获取设置页统一矩阵：数据类别 × 环境根，含当前绑定与物理路径。"""
        return self._system_domain.scope_get_matrix()

    def scope_preview_change(
        self, category: str, mode: str, root_id: str = None, space_id: str = None
    ) -> dict:
        """切换前影响面预览（不落盘、不迁移）。"""
        return self._system_domain.scope_preview_change(category, mode, root_id, space_id)

    def scope_set(self, category: str, mode: str, root_id: str = None, space_id: str = None) -> dict:
        """设置某类数据在指定根上的 scope 绑定。"""
        return self._system_domain.scope_set(category, mode, root_id, space_id)

    def scope_get_epoch(self, category: str = None, root_id: str = None) -> dict:
        """查询 scope 版本号（前端用于缓存失效判断）。"""
        return self._system_domain.scope_get_epoch(category, root_id)

    def manifest_export(self) -> dict:
        """导出索引快照（不含密钥/API Key/环境变量值）。"""
        return self._system_domain.manifest_export()

    def manifest_preview_import(self, content: str) -> dict:
        """导入前校验与影响预览。"""
        return self._system_domain.manifest_preview_import(content)

    def manifest_import(self, content: str, options: dict = None) -> dict:
        """导入索引：校验 → 预览 → 备份 → 原子应用 → 失败回滚。"""
        return self._system_domain.manifest_import(content, options)

    def onboarding_get_state(self) -> dict:
        """首启/指针失效状态。"""
        return self._system_domain.onboarding_get_state()

    def onboarding_relocate(self, root: str) -> dict:
        """指针失效时重新定位用户数据根（不复制、不删除数据）。"""
        return self._system_domain.onboarding_relocate(root)

    def userdata_set_root(self, root: str, copy_current: bool = False) -> dict:
        """更改用户数据目录（写机器级指针；可选复制当前数据）。"""
        return self._system_domain.userdata_set_root(root, copy_current)

    def userdata_set_runtime_dir(self, path: str = "") -> dict:
        """设置运行数据目录（日志/缓存/WebView2 的父目录），重启后生效。"""
        return self._system_domain.userdata_set_runtime_dir(path)

    def userdata_inspect_root(self, path: str) -> dict:
        """检查目标目录是否已有业务数据（“仅切换”前的覆盖策略确认）。"""
        return self._system_domain.userdata_inspect_root(path)

    def userdata_start_migration(self, source_root: str, target_root: str = None) -> dict:
        """启动旧数据迁移（后台任务，源目录只读）。"""
        return self._system_domain.userdata_start_migration(source_root, target_root)

    def userdata_migration_status(self) -> dict:
        """查询迁移进度与结果。"""
        return self._system_domain.userdata_migration_status()

    def userdata_clean_cache(self, scopes: list = None) -> dict:
        """清理缓存/日志（可安全删除，下次启动自动重建）。"""
        return self._system_domain.userdata_clean_cache(scopes)

    def userdata_wipe_business(self) -> dict:
        """请求清空业务数据（资产/提示词/工作流/对话/密钥/配置/备份）。"""
        return self._system_domain.userdata_wipe_business()

    def userdata_restart_app(self) -> dict:
        """重启应用（已在运行状态变更数据目录/清理后使用）。"""
        return self._system_domain.userdata_restart_app()

    def userdata_open_folder(self, path: str = None) -> dict:
        """在资源管理器中打开用户数据目录。"""
        return self._system_domain.userdata_open_folder(path)

    def list_system_log_files(self):
        """列出系统运行日志文件。"""
        return self._system_domain.list_system_log_files()

    def read_system_log_file(self, file_path: str = None):
        """读取系统运行日志内容。"""
        return self._system_domain.read_system_log_file(file_path)

    def list_comfyui_log_files(self):
        """列出 ComfyUI 终端日志历史文件。"""
        return self._system_domain.list_comfyui_log_files()

    def read_comfyui_log_file(self, file_path: str = None):
        """读取 ComfyUI 终端日志内容。"""
        return self._system_domain.read_comfyui_log_file(file_path)

    def cleanup_logs(self):
        """立即清理日志。"""
        return self._system_domain.cleanup_logs()

    def create_log_backup(self):
        """立即备份日志。"""
        return self._system_domain.create_log_backup()

    def list_log_backups(self):
        """列出日志备份。"""
        return self._system_domain.list_log_backups()

    def delete_log_backup(self, file_path: str):
        """删除日志备份。"""
        return self._system_domain.delete_log_backup(file_path)
