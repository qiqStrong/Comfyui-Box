"""
环境与运行时路由 Mixin（bridge/routes/environment_routes.py）

仅包含单行转发：`return self._environment_domain.<同名方法>(...)`。
实现见 bridge/domains/environment_domain.py。
"""

from typing import Dict


class EnvironmentRoutes:
    """环境与运行时前端入口路由。"""

    def start_async_dependencies_update(self):
        """启动异步依赖信息更新"""
        return self._environment_domain.start_async_dependencies_update()

    def get_environments(self):
        """Get all environments."""
        return self._environment_domain.get_environments()

    def add_environment(self, path, name=None, lang="en"):
        """Add a new environment."""
        return self._environment_domain.add_environment(path, name, lang)

    def delete_environment(self, env_id):
        """Delete an environment."""
        return self._environment_domain.delete_environment(env_id)

    def set_current_environment(self, env_id):
        """Set the current active environment."""
        return self._environment_domain.set_current_environment(env_id)

    def reorder_environments(self, env_ids):
        """Reorder environments."""
        return self._environment_domain.reorder_environments(env_ids)

    def update_environment(self, env_id, config):
        """Update environment configuration."""
        return self._environment_domain.update_environment(env_id, config)

    def scan_environment(self, path, lang="en"):
        """Scan a ComfyUI environment."""
        return self._environment_domain.scan_environment(path, lang)

    def get_dependencies(self, env_id):
        """Get dependency information for an environment."""
        return self._environment_domain.get_dependencies(env_id)

    def export_config(self, env_id):
        """Export environment configuration."""
        return self._environment_domain.export_config(env_id)

    def import_config(self, config_data):
        """Import environment configuration."""
        return self._environment_domain.import_config(config_data)

    def get_compute_devices(self):
        """获取计算设备列表"""
        return self._environment_domain.get_compute_devices()

    def get_pytorch_backend(self, env_id):
        """获取指定环境的 PyTorch 后端信息"""
        return self._environment_domain.get_pytorch_backend(env_id)

    def get_filtered_compute_devices(self, env_id):
        """获取过滤后的计算设备列表（根据 PyTorch 后端兼容性）"""
        return self._environment_domain.get_filtered_compute_devices(env_id)

    def apply_preset(self, env_id, preset_id):
        """应用预设方案到环境"""
        return self._environment_domain.apply_preset(env_id, preset_id)

    def get_presets(self):
        """获取所有预设方案"""
        return self._environment_domain.get_presets()

    def add_model_path_config(self, env_id, config):
        """添加模型路径配置"""
        return self._environment_domain.add_model_path_config(env_id, config)

    def update_model_path_config(self, env_id, config_name, config):
        """更新模型路径配置"""
        return self._environment_domain.update_model_path_config(env_id, config_name, config)

    def delete_model_path_config(self, env_id, config_name):
        """删除模型路径配置"""
        return self._environment_domain.delete_model_path_config(env_id, config_name)

    def generate_model_paths_yaml(self, env_id):
        """生成模型路径 YAML 文件"""
        return self._environment_domain.generate_model_paths_yaml(env_id)

    def read_model_paths_yaml(self, comfyui_path: str):
        """读取 ComfyUI 根目录下 extra_model_paths.yaml 的原始内容"""
        return self._environment_domain.read_model_paths_yaml(comfyui_path)

    def write_model_paths_yaml(self, comfyui_path: str, content: str):
        """直接写入 extra_model_paths.yaml"""
        return self._environment_domain.write_model_paths_yaml(comfyui_path, content)

    def detect_model_paths_structure(self, path):
        """检测目录结构，识别模型路径配置"""
        return self._environment_domain.detect_model_paths_structure(path)

    def get_launch_args(self, env_id):
        """获取启动参数列表"""
        return self._environment_domain.get_launch_args(env_id)

    def export_preset(self, env_id, name, description="", vram_requirement="N/A"):
        """导出当前环境配置为预设"""
        return self._environment_domain.export_preset(env_id, name, description, vram_requirement)

    def import_preset(self, preset_data, env_id):
        """从预设数据导入配置到环境"""
        return self._environment_domain.import_preset(preset_data, env_id)

    def create_custom_preset(self, env_id, preset_id=None, name="用户预设", description=""):
        """创建用户预设"""
        return self._environment_domain.create_custom_preset(env_id, preset_id, name, description)

    def delete_custom_preset(self, preset_id):
        """删除用户预设"""
        return self._environment_domain.delete_custom_preset(preset_id)

    def update_custom_preset(self, preset_id, updates):
        """更新用户预设"""
        return self._environment_domain.update_custom_preset(preset_id, updates)

    def get_preset_details(self, preset_id):
        """获取预设详细信息"""
        return self._environment_domain.get_preset_details(preset_id)

    def get_all_presets(self):
        """获取所有预设列表（包含索引信息）"""
        return self._environment_domain.get_all_presets()

    def validate_config(self, config):
        """验证配置的完整性和正确性"""
        return self._environment_domain.validate_config(config)

    def get_config_version_info(self):
        """获取配置版本信息"""
        return self._environment_domain.get_config_version_info()

    def migrate_config(self, config, from_version=None, to_version=None):
        """迁移配置到指定版本"""
        return self._environment_domain.migrate_config(config, from_version, to_version)

    def upgrade_config_to_latest(self, config):
        """升级配置到最新版本"""
        return self._environment_domain.upgrade_config_to_latest(config)

    def transform_config_to_frontend(self, config):
        """将后端配置（snake_case）转换为前端配置（camelCase）"""
        return self._environment_domain.transform_config_to_frontend(config)

    def transform_config_to_backend(self, config):
        """将前端配置（camelCase）转换为后端配置（snake_case）"""
        return self._environment_domain.transform_config_to_backend(config)

    def get_current_log_file(self):
        """获取当前日志文件路径"""
        return self._environment_domain.get_current_log_file()

    def read_log_file(self, file_path: str = None):
        """读取日志文件内容"""
        return self._environment_domain.read_log_file(file_path)

    def list_log_files(self):
        """列出所有历史日志文件"""
        return self._environment_domain.list_log_files()

    def start_comfyui(self, env_id):
        """启动 ComfyUI"""
        return self._environment_domain.start_comfyui(env_id)

    def stop_comfyui(self):
        """停止 ComfyUI"""
        return self._environment_domain.stop_comfyui()

    def get_comfyui_status(self):
        """获取 ComfyUI 运行状态"""
        return self._environment_domain.get_comfyui_status()

    def get_versions(self, version_type='stable', page=1, page_size=20, branch=None, force_refresh=False):
        """获取版本列表（支持增量获取）"""
        return self._environment_domain.get_versions(version_type, page, page_size, branch, force_refresh)

    def get_current_version(self):
        """获取当前版本信息"""
        return self._environment_domain.get_current_version()

    def get_remote_info(self):
        """获取远端信息"""
        return self._environment_domain.get_remote_info()

    def switch_version(self, version_id, version_type, force=False):
        """切换版本"""
        return self._environment_domain.switch_version(version_id, version_type, force)

    def rollback_version(self, commit_hash):
        """回退到指定版本"""
        return self._environment_domain.rollback_version(commit_hash)

    def update_dependencies(self):
        """更新依赖"""
        return self._environment_domain.update_dependencies()

    def get_dependency_update_log(self):
        """读取当前（或最近一次）依赖更新的日志内容（供版本切换弹窗实时显示）"""
        return self._environment_domain.get_dependency_update_log()

    def restart_process(self):
        """重启进程"""
        return self._environment_domain.restart_process()

    def check_process_status(self):
        """检查进程状态"""
        return self._environment_domain.check_process_status()

    def update_remote_url(self, url):
        """更新远端地址"""
        return self._environment_domain.update_remote_url(url)

    def fix_git_ownership(self):
        """修复 Git 所有权问题"""
        return self._environment_domain.fix_git_ownership()

    def get_branches(self):
        """获取分支列表"""
        return self._environment_domain.get_branches()

    def switch_branch(self, branch_name):
        """切换分支"""
        return self._environment_domain.switch_branch(branch_name)

    def check_comfyui_processes(self):
        """检查系统中的 ComfyUI 进程"""
        return self._environment_domain.check_comfyui_processes()

    def kill_process(self, pid: int) -> Dict:
        """终止指定进程"""
        return self._environment_domain.kill_process(pid)

    def get_geek_presets(self):
        """获取所有极客模式预设"""
        return self._environment_domain.get_geek_presets()

    def get_geek_preset(self, preset_id: str):
        """获取指定极客模式预设"""
        return self._environment_domain.get_geek_preset(preset_id)

    def create_geek_preset(self, name: str, description: str, args: str, preset_id: str = None):
        """创建极客模式预设"""
        return self._environment_domain.create_geek_preset(name, description, args, preset_id)

    def update_geek_preset(self, preset_id: str, name: str = None, description: str = None, args: str = None):
        """更新极客模式预设"""
        return self._environment_domain.update_geek_preset(preset_id, name, description, args)

    def delete_geek_preset(self, preset_id: str):
        """删除极客模式预设"""
        return self._environment_domain.delete_geek_preset(preset_id)

    def validate_geek_args(self, args: str):
        """验证极客模式参数"""
        return self._environment_domain.validate_geek_args(args)

    def dependency_detect_cuda_version(self):
        """检测系统 CUDA 版本"""
        return self._environment_domain.dependency_detect_cuda_version()

    def dependency_fetch_pytorch_versions(self, cuda_version: str):
        """获取 PyTorch 可用版本列表"""
        return self._environment_domain.dependency_fetch_pytorch_versions(cuda_version)

    def dependency_install_pytorch(self, version: str, cuda_version: str, mirror_source: str = 'official'):
        """安装 PyTorch"""
        return self._environment_domain.dependency_install_pytorch(version, cuda_version, mirror_source)

    def dependency_search_package(self, package_name: str, mirror_source: str = 'official'):
        """搜索 PyPI 包信息"""
        return self._environment_domain.dependency_search_package(package_name, mirror_source)

    def dependency_get_installed_version(self, package_name: str):
        """获取已安装包的版本"""
        return self._environment_domain.dependency_get_installed_version(package_name)

    def dependency_fetch_package_versions(self, package_name: str, mirror_source: str = 'official'):
        """获取包的所有版本"""
        return self._environment_domain.dependency_fetch_package_versions(package_name, mirror_source)

    def dependency_install_package(self, package_name: str, version: str, mode: str, mirror_source: str = 'official'):
        """安装包"""
        return self._environment_domain.dependency_install_package(package_name, version, mode, mirror_source)

    def dependency_uninstall_package(self, package_name: str):
        """卸载包"""
        return self._environment_domain.dependency_uninstall_package(package_name)

    def dependency_install_from_requirements(self, file_path: str, mode: str, mirror_source: str = 'official'):
        """从 requirements.txt 安装依赖"""
        return self._environment_domain.dependency_install_from_requirements(file_path, mode, mirror_source)

    def dependency_select_file(self, file_types: str = 'all'):
        """打开文件选择对话框"""
        return self._environment_domain.dependency_select_file(file_types)

    def dependency_analyze_requirements_file(self, file_path: str):
        """分析 requirements.txt 文件中的依赖"""
        return self._environment_domain.dependency_analyze_requirements_file(file_path)

    def dependency_install_whl(self, file_path: str):
        """安装 .whl 文件"""
        return self._environment_domain.dependency_install_whl(file_path)

    def dependency_open_terminal(self):
        """打开终端并设置环境变量"""
        return self._environment_domain.dependency_open_terminal()

    def dependency_detect_environment(self):
        """检测环境信息"""
        return self._environment_domain.dependency_detect_environment()

    def dependency_analyze_logs_with_ai(self, logs: str, api_config_id: str = None):
        """使用 AI 分析日志"""
        return self._environment_domain.dependency_analyze_logs_with_ai(logs, api_config_id)

    def dependency_scan_dependencies(self):
        """扫描 ComfyUI 核心和所有插件的依赖"""
        return self._environment_domain.dependency_scan_dependencies()

    def dependency_check_package_status(self, package_name: str):
        """检查单个包的安装状态"""
        return self._environment_domain.dependency_check_package_status(package_name)

    def dependency_check_all_status(self, packages: list):
        """批量检查包的安装状态"""
        return self._environment_domain.dependency_check_all_status(packages)

    def dependency_get_plugins(self):
        """获取所有插件列表"""
        return self._environment_domain.dependency_get_plugins()

    def dependency_check_pipdeptree(self):
        """检查 pipdeptree 是否已安装"""
        return self._environment_domain.dependency_check_pipdeptree()

    def dependency_install_pipdeptree(self):
        """安装 pipdeptree 工具"""
        return self._environment_domain.dependency_install_pipdeptree()

    def dependency_analyze_dependencies(self):
        """分析当前环境的依赖树和冲突"""
        return self._environment_domain.dependency_analyze_dependencies()

    def dependency_fix_conflict(self, conflict_data: dict, mirror_source: str = 'official'):
        """修复单个依赖冲突"""
        return self._environment_domain.dependency_fix_conflict(conflict_data, mirror_source)

    def dependency_export_analysis_report(self, format: str, tree_data: list, conflicts_data: list):
        """导出依赖分析报告"""
        return self._environment_domain.dependency_export_analysis_report(format, tree_data, conflicts_data)

    def rescue_check_process(self):
        """检查 ComfyUI 进程是否正在运行"""
        return self._environment_domain.rescue_check_process()

    def rescue_create_snapshot(self, name: str, backup_option: str, include_git: bool, note: str):
        """创建环境快照"""
        return self._environment_domain.rescue_create_snapshot(name, backup_option, include_git, note)

    def rescue_list_snapshots(self):
        """列出当前环境的所有快照"""
        return self._environment_domain.rescue_list_snapshots()

    def rescue_delete_snapshot(self, snapshot_path: str):
        """删除指定的快照文件"""
        return self._environment_domain.rescue_delete_snapshot(snapshot_path)

    def rescue_update_snapshot(self, snapshot_path: str, name: str, note: str):
        """更新快照元数据（name 和 note）"""
        return self._environment_domain.rescue_update_snapshot(snapshot_path, name, note)

    def rescue_compute_diff(self, snapshot_path: str):
        """计算当前环境与快照之间的差异"""
        return self._environment_domain.rescue_compute_diff(snapshot_path)

    def rescue_smart_rollback(self, snapshot_path: str):
        """执行智能回滚（基于差异对比）"""
        return self._environment_domain.rescue_smart_rollback(snapshot_path)

    def rescue_direct_restore(self, snapshot_path: str, restore_mode: str):
        """执行直接恢复（覆盖式）"""
        return self._environment_domain.rescue_direct_restore(snapshot_path, restore_mode)
