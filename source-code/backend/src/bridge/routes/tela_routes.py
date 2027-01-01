"""
Tela 引擎配置路由 Mixin（bridge/routes/tela_routes.py）

仅包含单行转发：`return self._tela_domain.<同名方法>(...)`。
实现见 bridge/domains/tela_domain.py。
"""

from typing import Dict, List


class TelaRoutes:
    """Tela 配置、安装与模型目录前端入口路由。"""

    def tela_get_overview(self) -> Dict:
        """获取 Tela 引擎概览。"""
        return self._tela_domain.tela_get_overview()

    def tela_check_update(self, force: bool = False) -> Dict:
        """检查 tela 更新。"""
        return self._tela_domain.tela_check_update(force)

    def tela_start_install(self, version: str, download_url: str, asset_name: str, sha256: str = "") -> Dict:
        """开始下载并安装/更新 tela。"""
        return self._tela_domain.tela_start_install(version, download_url, asset_name, sha256)

    def tela_get_install_status(self) -> Dict:
        """获取安装进度。"""
        return self._tela_domain.tela_get_install_status()

    def tela_cancel_install(self) -> Dict:
        """取消安装。"""
        return self._tela_domain.tela_cancel_install()

    def tela_run_doctor(self) -> Dict:
        """运行 tela doctor 体检。"""
        return self._tela_domain.tela_run_doctor()

    def tela_get_config(self) -> Dict:
        """获取 Tela 配置。"""
        return self._tela_domain.tela_get_config()

    def tela_update_config(self, updates: Dict) -> Dict:
        """保存 Tela 配置。"""
        return self._tela_domain.tela_update_config(updates)

    def tela_reset_config(self) -> Dict:
        """重置 Tela 配置。"""
        return self._tela_domain.tela_reset_config()

    def tela_get_launch_preview(self) -> Dict:
        """获取启动参数与环境变量预览。"""
        return self._tela_domain.tela_get_launch_preview()

    def tela_get_engine_presets(self) -> Dict:
        """获取引擎预设。"""
        return self._tela_domain.tela_get_engine_presets()

    def tela_save_engine_preset(self, name: str, description: str, values: Dict) -> Dict:
        """保存自定义引擎预设。"""
        return self._tela_domain.tela_save_engine_preset(name, description, values)

    def tela_delete_engine_preset(self, preset_id: str) -> Dict:
        """删除自定义引擎预设。"""
        return self._tela_domain.tela_delete_engine_preset(preset_id)

    def tela_get_model_roots(self) -> Dict:
        """获取模型根目录列表。"""
        return self._tela_domain.tela_get_model_roots()

    def tela_add_model_root(self, path: str, label: str = "", writable: bool = False) -> Dict:
        """新增模型根目录。"""
        return self._tela_domain.tela_add_model_root(path, label, writable)

    def tela_update_model_root(self, root_id: str, updates: Dict) -> Dict:
        """更新模型根目录。"""
        return self._tela_domain.tela_update_model_root(root_id, updates)

    def tela_remove_model_root(self, root_id: str) -> Dict:
        """移除模型根目录。"""
        return self._tela_domain.tela_remove_model_root(root_id)

    def tela_reorder_model_roots(self, root_ids: List[str]) -> Dict:
        """重排模型根目录。"""
        return self._tela_domain.tela_reorder_model_roots(root_ids)

    def tela_discover_model_roots(self) -> Dict:
        """从 ComfyUI 环境发现模型目录。"""
        return self._tela_domain.tela_discover_model_roots()

    def tela_refresh_model_view(self) -> Dict:
        """刷新模型合并视图。"""
        return self._tela_domain.tela_refresh_model_view()
