"""
插件与市场领域 API（bridge/domains/plugin_domain.py）

层级：Api（唯一入口容器）→ 领域模块 → 能力组（不再往下分目录）
单一维度：按业务能力归属划分。本域承载插件管理与其获取渠道（市场），
安装来源（本地/市场）不拆分为两个域。

能力组：
- 市场浏览与搜索：marketplace_get_plugins / marketplace_get_recommended_plugins / marketplace_search_plugins / marketplace_extended_search / marketplace_refresh_plugins
- 市场安装与进度：marketplace_install_plugin / marketplace_check_dependencies / marketplace_get_install_progress / marketplace_cancel_installation / marketplace_get_installed_plugins_status
- 插件生命周期：get_plugins / search_plugins / refresh_plugins / refresh_plugin_git_info / get_refresh_progress / cancel_background_update / update_plugin / update_all_plugins / uninstall_plugin / toggle_plugin_enabled / open_plugin_folder
- 插件版本与仓库：get_update_info / switch_plugin_branch / get_plugin_branches / set_plugin_remote_url / switch_plugin_version / check_git_permissions / fix_git_permissions
- 依赖与元信息：get_plugin_dependencies / install_dependency / get_plugin_readme / get_plugin_categories / detect_plugin_conflicts
- 插件备注：get_plugin_note / save_plugin_note / get_all_plugin_notes
"""

from typing import Dict, Optional

from backend.src.utils.logger import app_logger as logger


class PluginMarketDomain:
    def __init__(self, plugin_controller, marketplace_controller):
        self._plugin_controller = plugin_controller
        self._marketplace_controller = marketplace_controller

    def get_plugins(self, use_cache: bool = True):
        """获取插件列表"""
        return self._plugin_controller.get_plugins(use_cache)

    def search_plugins(self, keyword: str):
        """搜索插件"""
        return self._plugin_controller.search_plugins(keyword)

    def refresh_plugins(self):
        """刷新插件列表"""
        return self._plugin_controller.refresh_plugins()

    def refresh_plugin_git_info(self, plugin_name: str):
        """
        刷新单个插件的 Git 信息
        
        Args:
            plugin_name: 插件名称
            
        Returns:
            dict: 刷新结果，包含更新后的插件信息
        """
        return self._plugin_controller.refresh_plugin_git_info(plugin_name)

    def get_refresh_progress(self):
        """获取刷新进度"""
        return self._plugin_controller.get_refresh_progress()

    def cancel_background_update(self):
        """取消后台更新任务"""
        return self._plugin_controller.cancel_background_update()

    def get_plugin_dependencies(self, plugin_name: str):
        """获取插件依赖"""
        return self._plugin_controller.get_plugin_dependencies(plugin_name)

    def install_dependency(self, plugin_name: str, package: str, version: str = "", pip_options: list = None):
        """
        安装依赖
        
        Args:
            plugin_name: 插件名称
            package: 包名
            version: 版本要求
            pip_options: pip 额外选项列表（可选，如 ["--extra-index-url", "https://..."]）
        
        Returns:
            安装结果
        """
        return self._plugin_controller.install_dependency(plugin_name, package, version, pip_options)

    def get_plugin_tasks(self):
        """获取统一插件任务池快照（安装/更新/切换/卸载/启停/依赖安装）"""
        return self._plugin_controller.get_plugin_tasks()

    def cancel_plugin_task(self, task_id: str):
        """取消统一任务池中的插件任务"""
        return self._plugin_controller.cancel_plugin_task(task_id)

    def submit_update_plugin(self, plugin_name: str, force: bool = False):
        """异步提交单个插件更新任务"""
        return self._plugin_controller.submit_update_plugin(plugin_name, force=force)

    def submit_update_all_plugins(self, python_path: Optional[str] = None, max_workers: Optional[int] = None):
        """异步提交批量更新任务"""
        return self._plugin_controller.submit_update_all_plugins(python_path, max_workers)

    def submit_switch_plugin_branch(self, plugin_name: str, branch: str, commit_hash: str = None, commit_date: str = None):
        """异步提交切换分支任务"""
        return self._plugin_controller.submit_switch_plugin_branch(plugin_name, branch, commit_hash, commit_date)

    def submit_switch_plugin_version(self, plugin_name: str, commit_hash: str, commit_date: str = None, behind_commits: int = None, force: bool = False):
        """异步提交切换版本任务"""
        return self._plugin_controller.submit_switch_plugin_version(
            plugin_name, commit_hash, commit_date=commit_date,
            behind_commits=behind_commits, force=force
        )

    def submit_uninstall_plugin(self, plugin_name: str):
        """异步提交卸载任务"""
        return self._plugin_controller.submit_uninstall_plugin(plugin_name)

    def submit_toggle_plugin_enabled(self, plugin_name: str, enabled: bool):
        """异步提交启用/禁用任务"""
        return self._plugin_controller.submit_toggle_plugin_enabled(plugin_name, enabled)

    def submit_install_dependency(self, plugin_name: str, package: str, version: str = "", pip_options: list = None):
        """异步提交依赖安装任务"""
        return self._plugin_controller.submit_install_dependency(plugin_name, package, version, pip_options=pip_options)

    def update_plugin(self, plugin_name: str, force: bool = False):
        """
        更新插件
        
        Args:
            plugin_name: 插件名称
            force: 是否强制覆盖本地修改
            
        Returns:
            dict: 更新结果
        """
        return self._plugin_controller.update_plugin(plugin_name, force=force)

    def update_all_plugins(self, python_path: Optional[str] = None, max_workers: Optional[int] = None):
        """
        一键更新所有插件
        
        Args:
            python_path: Python 可执行文件路径（可选）
            max_workers: Git 并发数（可选）
        
        Returns:
            dict: 更新结果
        """
        return self._plugin_controller.update_all_plugins(python_path, max_workers)

    def get_update_info(self, plugin_name: str):
        """获取更新信息"""
        return self._plugin_controller.get_update_info(plugin_name)

    def switch_plugin_branch(
        self, 
        plugin_name: str, 
        branch: str,
        commit_hash: str = None,
        commit_date: str = None
    ):
        """
        切换插件分支
        
        Args:
            plugin_name: 插件名称
            branch: 分支名
            commit_hash: 分支的 commit hash（可选）
            commit_date: 分支的 commit date（可选）
        """
        return self._plugin_controller.switch_branch(plugin_name, branch, commit_hash, commit_date)

    def get_plugin_branches(self, plugin_name: str):
        """获取插件分支列表"""
        return self._plugin_controller.get_branches(plugin_name)

    def uninstall_plugin(self, plugin_name: str):
        """卸载插件"""
        return self._plugin_controller.uninstall_plugin(plugin_name)

    def get_plugin_readme(self, plugin_name: str, language: str = "zh"):
        """读取插件 README 内容（Markdown 文本）"""
        return self._plugin_controller.get_plugin_readme(plugin_name, language)

    def get_plugin_categories(self):
        """获取插件分类定义列表"""
        return self._plugin_controller.get_plugin_categories()

    def open_plugin_folder(self, plugin_name: str):
        """打开插件文件夹"""
        return self._plugin_controller.open_plugin_folder(plugin_name)

    def detect_plugin_conflicts(self):
        """检测插件依赖冲突"""
        return self._plugin_controller.detect_conflicts()

    def toggle_plugin_enabled(self, plugin_name: str, enabled: bool):
        """切换插件启用/禁用状态"""
        return self._plugin_controller.toggle_plugin_enabled(plugin_name, enabled)

    def check_git_permissions(self):
        """检查 Git 权限"""
        return self._plugin_controller.check_git_permissions()

    def fix_git_permissions(self):
        """修复 Git 权限"""
        return self._plugin_controller.fix_git_permissions()

    def set_plugin_remote_url(self, plugin_name: str, remote_url: str) -> Dict:
        """
        设置插件的远端地址
        
        当插件目录未配置远端地址时，用户可以通过此 API 手动设置远端地址。
        设置成功后会自动尝试 fetch 验证连接。
        
        Args:
            plugin_name: 插件名称
            remote_url: 远端仓库地址
            
        Returns:
            dict: {
                "success": bool,
                "message": str,  # 成功消息
                "error": str    # 错误消息（失败时）
            }
        """
        return self._plugin_controller.set_plugin_remote_url(plugin_name, remote_url)

    def switch_plugin_version(self, plugin_name: str, commit_hash: str, commit_date: str = None, behind_commits: int = None, force: bool = False) -> Dict:
        """
        切换插件版本（增强版 - 支持进度回调、备份和依赖检测）
        
        Args:
            plugin_name: 插件名称
            commit_hash: 目标提交哈希值
            commit_date: 提交日期（可选，前端已获取）
            behind_commits: 落后提交数（可选，前端已计算）
            force: 是否强制覆盖本地修改
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "plugin": dict  # 更新后的插件信息（成功时）
            }
        """
        try:
            if not plugin_name or not isinstance(plugin_name, str):
                return {
                    "success": False,
                    "message": "插件名称无效"
                }
            
            if not commit_hash or not isinstance(commit_hash, str):
                return {
                    "success": False,
                    "message": "提交哈希值无效"
                }
            
            if len(commit_hash) < 7 or not all(c in '0123456789abcdefABCDEF' for c in commit_hash):
                return {
                    "success": False,
                    "message": "提交哈希值格式无效"
                }
            
            logger.info(f"[API] 开始切换插件版本: {plugin_name} -> {commit_hash}")
            
            result = self._plugin_controller.switch_plugin_version(
                plugin_name,
                commit_hash,
                commit_date=commit_date,
                behind_commits=behind_commits,
                force=force
            )
            
            if result.get('success'):
                logger.info(f"[API] 插件版本切换成功: {plugin_name}")
            else:
                logger.error(f"[API] 插件版本切换失败: {plugin_name}, 错误: {result.get('error') or result.get('message')}")
            
            return result
            
        except Exception as e:
            logger.error(f"[API] 切换插件版本时发生异常: {str(e)}")
            import traceback
            traceback.print_exc()
            
            return {
                "success": False,
                "message": f"切换版本失败: {str(e)}"
            }

    def get_plugin_note(self, plugin_name: str):
        """
        获取插件备注
        
        Args:
            plugin_name: 插件名称（支持带 .disabled 后缀）
            
        Returns:
            dict: {
                "success": bool,
                "note": str or None
            }
        """
        try:
            from backend.src.core.plugin.plugin_notes import get_plugin_note
            note = get_plugin_note(plugin_name)
            return {
                "success": True,
                "note": note
            }
        except Exception as e:
            logger.error(f"[API] 获取插件备注失败: {str(e)}")
            return {
                "success": False,
                "note": None,
                "error": str(e)
            }

    def save_plugin_note(self, plugin_name: str, note: str):
        """
        保存插件备注
        
        Args:
            plugin_name: 插件名称（支持带 .disabled 后缀）
            note: 备注内容（空字符串表示删除备注）
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        try:
            from backend.src.core.plugin.plugin_notes import save_plugin_note
            result = save_plugin_note(plugin_name, note or "")
            if result:
                return {
                    "success": True,
                    "message": "备注保存成功"
                }
            else:
                return {
                    "success": False,
                    "message": "备注保存失败"
                }
        except Exception as e:
            logger.error(f"[API] 保存插件备注失败: {str(e)}")
            return {
                "success": False,
                "message": f"保存备注失败: {str(e)}"
            }

    def get_all_plugin_notes(self):
        """
        获取所有插件备注
        
        Returns:
            dict: {
                "success": bool,
                "notes": dict  # { plugin_id: note_content }
            }
        """
        try:
            from backend.src.core.plugin.plugin_notes import get_all_plugin_notes
            notes = get_all_plugin_notes()
            return {
                "success": True,
                "notes": notes
            }
        except Exception as e:
            logger.error(f"[API] 获取所有插件备注失败: {str(e)}")
            return {
                "success": False,
                "notes": {},
                "error": str(e)
            }

    def marketplace_get_plugins(self, use_cache: bool = True):
        """
        获取插件市场的插件列表
        
        Args:
            use_cache: 是否使用缓存
            
        Returns:
            dict: 插件列表响应
        """
        return self._marketplace_controller.get_plugins(use_cache)

    def marketplace_get_recommended_plugins(self, use_cache: bool = True):
        """
        获取推荐插件列表
        
        Args:
            use_cache: 是否使用缓存
            
        Returns:
            dict: 推荐插件列表响应
        """
        return self._marketplace_controller.get_recommended_plugins(use_cache)

    def marketplace_search_plugins(self, keyword: str):
        """
        搜索插件市场中的插件
        
        Args:
            keyword: 搜索关键词
            
        Returns:
            dict: 搜索结果
        """
        return self._marketplace_controller.search_plugins(keyword)

    def marketplace_extended_search(self, keyword: str):
        """
        拓展检索：通过 GitHub Search API 搜索匹配仓库，过滤掉已在市场中的插件。

        Args:
            keyword: 搜索关键词

        Returns:
            dict: 拓展检索结果（source='extended'）
        """
        return self._marketplace_controller.extended_search(keyword)

    def marketplace_refresh_plugins(self):
        """
        刷新插件市场列表（清除缓存）
        
        Returns:
            dict: 刷新结果
        """
        return self._marketplace_controller.refresh_plugins()

    def marketplace_install_plugin(self, github_url: str, auto_install_deps: bool = True):
        """
        从插件市场安装插件
        
        Args:
            github_url: GitHub 仓库地址
            auto_install_deps: 是否自动安装依赖
            
        Returns:
            dict: 安装结果
        """
        return self._marketplace_controller.install_plugin(github_url, auto_install_deps)

    def marketplace_check_dependencies(self, github_url: str):
        """
        检查插件依赖冲突
        
        Args:
            github_url: GitHub 仓库地址
            
        Returns:
            dict: 依赖冲突检查结果
        """
        return self._marketplace_controller.check_dependencies(github_url)

    def marketplace_get_install_progress(self, task_id: str):
        """
        获取插件安装进度
        
        Args:
            task_id: 任务 ID
            
        Returns:
            dict: 安装进度信息
        """
        return self._marketplace_controller.get_install_progress(task_id)

    def marketplace_get_install_tasks(self):
        """
        获取安装队列中的所有任务（运行中 / 排队中 / 最近完成）

        Returns:
            dict: 安装队列概况与任务列表
        """
        return self._marketplace_controller.get_install_tasks()

    def marketplace_cancel_installation(self, task_id: str):
        """
        取消正在进行的插件安装任务
        
        Args:
            task_id: 任务 ID
            
        Returns:
            dict: 取消结果
        """
        return self._marketplace_controller.cancel_installation(task_id)

    def marketplace_get_installed_plugins_status(self):
        """
        获取当前环境下已安装插件的状态
        
        Returns:
            dict: {
                'success': bool,
                'installed_plugins': [plugin_name1, plugin_name2, ...],
                'error': str (如果失败)
            }
        """
        return self._marketplace_controller.get_installed_plugins_status()
