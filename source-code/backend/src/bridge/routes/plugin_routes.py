"""
插件与市场路由 Mixin（bridge/routes/plugin_routes.py）

仅包含单行转发：`return self._plugin_domain.<同名方法>(...)`。
实现见 bridge/domains/plugin_domain.py。
"""

from typing import Dict, Optional


class PluginRoutes:
    """插件与市场前端入口路由。"""

    def get_plugins(self, use_cache: bool = True):
        """获取插件列表"""
        return self._plugin_domain.get_plugins(use_cache)

    def search_plugins(self, keyword: str):
        """搜索插件"""
        return self._plugin_domain.search_plugins(keyword)

    def refresh_plugins(self):
        """刷新插件列表"""
        return self._plugin_domain.refresh_plugins()

    def refresh_plugin_git_info(self, plugin_name: str):
        """刷新单个插件的 Git 信息"""
        return self._plugin_domain.refresh_plugin_git_info(plugin_name)

    def get_refresh_progress(self):
        """获取刷新进度"""
        return self._plugin_domain.get_refresh_progress()

    def cancel_background_update(self):
        """取消后台更新任务"""
        return self._plugin_domain.cancel_background_update()

    def get_plugin_dependencies(self, plugin_name: str):
        """获取插件依赖"""
        return self._plugin_domain.get_plugin_dependencies(plugin_name)

    def install_dependency(self, plugin_name: str, package: str, version: str = "", pip_options: list = None):
        """安装依赖"""
        return self._plugin_domain.install_dependency(plugin_name, package, version, pip_options)

    def get_plugin_tasks(self):
        """获取统一插件任务池快照"""
        return self._plugin_domain.get_plugin_tasks()

    def cancel_plugin_task(self, task_id: str):
        """取消统一任务池中的插件任务"""
        return self._plugin_domain.cancel_plugin_task(task_id)

    def submit_update_plugin(self, plugin_name: str, force: bool = False):
        """异步提交单个插件更新任务"""
        return self._plugin_domain.submit_update_plugin(plugin_name, force)

    def submit_update_all_plugins(self, python_path: Optional[str] = None, max_workers: Optional[int] = None):
        """异步提交批量更新任务"""
        return self._plugin_domain.submit_update_all_plugins(python_path, max_workers)

    def submit_switch_plugin_branch(self, plugin_name: str, branch: str, commit_hash: str = None, commit_date: str = None):
        """异步提交切换分支任务"""
        return self._plugin_domain.submit_switch_plugin_branch(plugin_name, branch, commit_hash, commit_date)

    def submit_switch_plugin_version(self, plugin_name: str, commit_hash: str, commit_date: str = None, behind_commits: int = None, force: bool = False):
        """异步提交切换版本任务"""
        return self._plugin_domain.submit_switch_plugin_version(plugin_name, commit_hash, commit_date, behind_commits, force)

    def submit_uninstall_plugin(self, plugin_name: str):
        """异步提交卸载任务"""
        return self._plugin_domain.submit_uninstall_plugin(plugin_name)

    def submit_toggle_plugin_enabled(self, plugin_name: str, enabled: bool):
        """异步提交启用/禁用任务"""
        return self._plugin_domain.submit_toggle_plugin_enabled(plugin_name, enabled)

    def submit_install_dependency(self, plugin_name: str, package: str, version: str = "", pip_options: list = None):
        """异步提交依赖安装任务"""
        return self._plugin_domain.submit_install_dependency(plugin_name, package, version, pip_options)

    def update_plugin(self, plugin_name: str, force: bool = False):
        """更新插件"""
        return self._plugin_domain.update_plugin(plugin_name, force)

    def update_all_plugins(self, python_path: Optional[str] = None, max_workers: Optional[int] = None):
        """一键更新所有插件"""
        return self._plugin_domain.update_all_plugins(python_path, max_workers)

    def get_update_info(self, plugin_name: str):
        """获取更新信息"""
        return self._plugin_domain.get_update_info(plugin_name)

    def switch_plugin_branch(
        self, 
        plugin_name: str, 
        branch: str,
        commit_hash: str = None,
        commit_date: str = None
    ):
        """切换插件分支"""
        return self._plugin_domain.switch_plugin_branch(plugin_name, branch, commit_hash, commit_date)

    def get_plugin_branches(self, plugin_name: str):
        """获取插件分支列表"""
        return self._plugin_domain.get_plugin_branches(plugin_name)

    def uninstall_plugin(self, plugin_name: str):
        """卸载插件"""
        return self._plugin_domain.uninstall_plugin(plugin_name)

    def get_plugin_readme(self, plugin_name: str, language: str = "zh"):
        """读取插件 README 内容（Markdown 文本）"""
        return self._plugin_domain.get_plugin_readme(plugin_name, language)

    def get_plugin_categories(self):
        """获取插件分类定义列表"""
        return self._plugin_domain.get_plugin_categories()

    def open_plugin_folder(self, plugin_name: str):
        """打开插件文件夹"""
        return self._plugin_domain.open_plugin_folder(plugin_name)

    def detect_plugin_conflicts(self):
        """检测插件依赖冲突"""
        return self._plugin_domain.detect_plugin_conflicts()

    def toggle_plugin_enabled(self, plugin_name: str, enabled: bool):
        """切换插件启用/禁用状态"""
        return self._plugin_domain.toggle_plugin_enabled(plugin_name, enabled)

    def check_git_permissions(self):
        """检查 Git 权限"""
        return self._plugin_domain.check_git_permissions()

    def fix_git_permissions(self):
        """修复 Git 权限"""
        return self._plugin_domain.fix_git_permissions()

    def set_plugin_remote_url(self, plugin_name: str, remote_url: str) -> Dict:
        """设置插件的远端地址"""
        return self._plugin_domain.set_plugin_remote_url(plugin_name, remote_url)

    def switch_plugin_version(self, plugin_name: str, commit_hash: str, commit_date: str = None, behind_commits: int = None, force: bool = False) -> Dict:
        """切换插件版本（增强版 - 支持进度回调、备份和依赖检测）"""
        return self._plugin_domain.switch_plugin_version(plugin_name, commit_hash, commit_date, behind_commits, force)

    def get_plugin_note(self, plugin_name: str):
        """获取插件备注"""
        return self._plugin_domain.get_plugin_note(plugin_name)

    def save_plugin_note(self, plugin_name: str, note: str):
        """保存插件备注"""
        return self._plugin_domain.save_plugin_note(plugin_name, note)

    def get_all_plugin_notes(self):
        """获取所有插件备注"""
        return self._plugin_domain.get_all_plugin_notes()

    def marketplace_get_plugins(self, use_cache: bool = True):
        """获取插件市场的插件列表"""
        return self._plugin_domain.marketplace_get_plugins(use_cache)

    def marketplace_get_recommended_plugins(self, use_cache: bool = True):
        """获取推荐插件列表"""
        return self._plugin_domain.marketplace_get_recommended_plugins(use_cache)

    def marketplace_search_plugins(self, keyword: str):
        """搜索插件市场中的插件"""
        return self._plugin_domain.marketplace_search_plugins(keyword)

    def marketplace_extended_search(self, keyword: str):
        """拓展检索：通过 GitHub Search API 搜索匹配仓库，过滤掉已在市场中的插件。"""
        return self._plugin_domain.marketplace_extended_search(keyword)

    def marketplace_refresh_plugins(self):
        """刷新插件市场列表（清除缓存）"""
        return self._plugin_domain.marketplace_refresh_plugins()

    def marketplace_install_plugin(self, github_url: str, auto_install_deps: bool = True):
        """从插件市场安装插件"""
        return self._plugin_domain.marketplace_install_plugin(github_url, auto_install_deps)

    def marketplace_check_dependencies(self, github_url: str):
        """检查插件依赖冲突"""
        return self._plugin_domain.marketplace_check_dependencies(github_url)

    def marketplace_get_install_progress(self, task_id: str):
        """获取插件安装进度"""
        return self._plugin_domain.marketplace_get_install_progress(task_id)

    def marketplace_get_install_tasks(self):
        """获取安装队列中的所有任务"""
        return self._plugin_domain.marketplace_get_install_tasks()

    def marketplace_cancel_installation(self, task_id: str):
        """取消正在进行的插件安装任务"""
        return self._plugin_domain.marketplace_cancel_installation(task_id)

    def marketplace_get_installed_plugins_status(self):
        """获取当前环境下已安装插件的状态"""
        return self._plugin_domain.marketplace_get_installed_plugins_status()
