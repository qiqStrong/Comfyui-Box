"""
环境与运行时领域 API（bridge/domains/environment_domain.py）

层级：Api（组合根）← routes 路由 Mixin → 领域模块 → 能力组（方法）
单一维度：按业务能力归属划分。

能力组：
- 环境管理：get_environments / add_environment / delete_environment / ...
- 预设与配置：export_config / import_config / apply_preset / ... / validate_config
- 模型路径 YAML：add_model_path_config / read_model_paths_yaml / write_model_paths_yaml / ...
- ComfyUI 启停与日志：start_comfyui / stop_comfyui / get_comfyui_status / 日志读取 / 依赖异步更新
- 版本与 Git：get_versions / switch_version / rollback_version / get_branches / ...
- 依赖管理：dependency_*
- 救援快照：rescue_* / check_comfyui_processes / kill_process
- 极客预设：get_geek_presets / create_geek_preset / ...
"""

import threading
from datetime import datetime
from pathlib import Path
from typing import Dict

from backend.src.utils.logger import app_logger as logger


class EnvironmentDomain:
    def __init__(
        self,
        *,
        dependency_controller,
        environment_controller,
        rescue_controller,
        version_controller,
        workflow_config_manager,
        workflow_controller,
        settings_manager,
    ):
        self._dependency_controller = dependency_controller
        self._environment_controller = environment_controller
        self._rescue_controller = rescue_controller
        self._version_controller = version_controller
        self._workflow_config_manager = workflow_config_manager
        self._workflow_controller = workflow_controller
        self._settings_manager = settings_manager
        self._window = None
        self._comfyui_process = None
        self._dependencies_update_started = False

    def _set_window(self, window):
        """注入主窗口引用（ComfyUI 进程与子窗口需要）。"""
        self._window = window

    @property
    def comfyui_process(self):
        """已创建的 ComfyUI 进程对象；未创建时为 None。"""
        return self._comfyui_process

    def get_environments(self):
        """
        Get all environments.
        
        Returns:
            dict: Environments list response
        """
        try:
            result = self._environment_controller.get_environments()
            
            # 确保返回结构完整，即使环境列表为空
            if result.get("success"):
                environments = result.get("environments", [])
                current_id = result.get("current_environment_id")
                
                logger.debug(f"[API] get_environments 成功，环境数量: {len(environments)}")
                
                return {
                    "success": True,
                    "environments": environments,
                    "current_environment_id": current_id
                }
            else:
                error_msg = result.get("error_message", "未知错误")
                logger.error(f"[API] get_environments 失败: {error_msg}")
                
                return {
                    "success": False,
                    "error_message": error_msg,
                    "environments": [],
                    "current_environment_id": None
                }
        except Exception as e:
            logger.error(f"[API] get_environments 异常: {e}")
            import traceback
            traceback.print_exc()
            
            return {
                "success": False,
                "error_message": str(e),
                "environments": [],
                "current_environment_id": None
            }

    def add_environment(self, path, name=None, lang="en"):
        """
        Add a new environment.
        
        Args:
            path: Path to ComfyUI installation
            name: Optional name for the environment
            lang: Language code ("en" or "zh")
            
        Returns:
            dict: Operation result
        """
        result = self._environment_controller.add_environment(path, name, lang)

        if result.get("success"):
            # 添加环境后重置工作流控制器，确保下次访问时重新初始化
            self._workflow_controller.reset_initialization()

            # 清空 node_mapper 的本地插件缓存，确保下次检查时重新扫描
            from backend.src.utils.node_mapper import node_mapper
            node_mapper._local_plugins.clear()
            logger.info(f"环境添加成功，已重置工作流控制器和清空本地插件缓存")

        return result

    def delete_environment(self, env_id):
        """
        Delete an environment.
        
        Args:
            env_id: Environment ID
            
        Returns:
            dict: Operation result
        """
        result = self._environment_controller.delete_environment(env_id)
        if result.get("success"):
            self._workflow_config_manager.remove_env_path(env_id)
        return result

    def set_current_environment(self, env_id):
        """
        Set the current active environment.
        
        Args:
            env_id: Environment ID
            
        Returns:
            dict: Operation result
        """
        result = self._environment_controller.set_current_environment(env_id)
        
        if result.get("success"):
            self._workflow_controller.reset_initialization()
            
            # 清空 node_mapper 的本地插件缓存，确保下次检查时重新扫描
            from backend.src.utils.node_mapper import node_mapper
            node_mapper._local_plugins.clear()
            logger.info(f"环境切换成功，已重置工作流控制器和清空本地插件缓存: {env_id}")
        
        return result

    def reorder_environments(self, env_ids):
        """
        Reorder environments.
        
        Args:
            env_ids: List of environment IDs in the new order
            
        Returns:
            dict: Operation result
        """
        return self._environment_controller.reorder_environments(env_ids)

    def update_environment(self, env_id, config):
        """
        Update environment configuration.
        
        Args:
            env_id: Environment ID
            config: Configuration dictionary
            
        Returns:
            dict: Operation result
        """
        return self._environment_controller.update_environment(env_id, config)

    def scan_environment(self, path, lang="en"):
        """
        Scan a ComfyUI environment.
        
        Args:
            path: Path to ComfyUI installation
            lang: Language code ("en" or "zh")
            
        Returns:
            dict: Scan results
        """
        return self._environment_controller.scan_environment(path, lang)

    def get_dependencies(self, env_id):
        """
        Get dependency information for an environment.
        
        Args:
            env_id: Environment ID
            
        Returns:
            dict: Dependency information
        """
        return self._environment_controller.get_dependencies(env_id)

    def export_config(self, env_id):
        """
        Export environment configuration.
        
        Args:
            env_id: Environment ID
            
        Returns:
            dict: Exported configuration
        """
        return self._environment_controller.export_config(env_id)

    def import_config(self, config_data):
        """
        Import environment configuration.
        
        Args:
            config_data: Configuration JSON string
            
        Returns:
            dict: Operation result
        """
        return self._environment_controller.import_config(config_data)

    def get_compute_devices(self):
        """
        获取计算设备列表
        
        Returns:
            dict: 设备列表响应
        """
        return self._environment_controller.get_compute_devices()

    def get_pytorch_backend(self, env_id):
        """
        获取指定环境的 PyTorch 后端信息

        Args:
            env_id: 环境 ID

        Returns:
            dict: PyTorch 后端信息
        """
        return self._environment_controller.get_pytorch_backend(env_id)

    def get_filtered_compute_devices(self, env_id):
        """
        获取过滤后的计算设备列表（根据 PyTorch 后端兼容性）

        Args:
            env_id: 环境 ID

        Returns:
            dict: 过滤后的设备列表和 PyTorch 后端信息
        """
        return self._environment_controller.get_filtered_compute_devices(env_id)

    def apply_preset(self, env_id, preset_id):
        """
        应用预设方案到环境
        
        Args:
            env_id: 环境 ID
            preset_id: 预设方案 ID
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.apply_preset(env_id, preset_id)

    def get_presets(self):
        """
        获取所有预设方案
        
        Returns:
            dict: 预设方案列表
        """
        return self._environment_controller.get_presets()

    def add_model_path_config(self, env_id, config):
        """
        添加模型路径配置
        
        Args:
            env_id: 环境 ID
            config: 模型路径配置字典
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.add_model_path_config(env_id, config)

    def update_model_path_config(self, env_id, config_name, config):
        """
        更新模型路径配置
        
        Args:
            env_id: 环境 ID
            config_name: 配置名称
            config: 新的模型路径配置字典
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.update_model_path_config(env_id, config_name, config)

    def delete_model_path_config(self, env_id, config_name):
        """
        删除模型路径配置
        
        Args:
            env_id: 环境 ID
            config_name: 配置名称
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.delete_model_path_config(env_id, config_name)

    def generate_model_paths_yaml(self, env_id):
        """
        生成模型路径 YAML 文件
        
        Args:
            env_id: 环境 ID
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.generate_model_paths_yaml(env_id)

    def read_model_paths_yaml(self, comfyui_path: str):
        """
        读取 ComfyUI 根目录下 extra_model_paths.yaml 的原始内容

        「模型路径」页改为直接展示与编辑真实文件，不再维护一份与文件脱钩的表单配置。

        Args:
            comfyui_path: ComfyUI 根目录

        Returns:
            dict: {success, path, exists, content, error_message}
        """
        try:
            if not comfyui_path:
                return {
                    "success": False,
                    "error_code": "PATH_REQUIRED",
                    "error_message": "未配置 ComfyUI 路径"
                }
            
            yaml_path = Path(comfyui_path) / "extra_model_paths.yaml"
            if not yaml_path.exists():
                return {
                    "success": True,
                    "path": str(yaml_path),
                    "exists": False,
                    "content": ""
                }
            
            return {
                "success": True,
                "path": str(yaml_path),
                "exists": True,
                "content": yaml_path.read_text(encoding="utf-8")
            }
        except Exception as e:
            logger.error(f"[read_model_paths_yaml] 读取失败: {e}")
            return {
                "success": False,
                "error_code": "READ_FAILED",
                "error_message": str(e)
            }

    def write_model_paths_yaml(self, comfyui_path: str, content: str):
        """
        直接写入 extra_model_paths.yaml

        写入前会校验 YAML 语法并备份原文件，避免用户编辑出错导致 ComfyUI 启动失败。

        Args:
            comfyui_path: ComfyUI 根目录
            content: 完整的 YAML 文本

        Returns:
            dict: {success, path, backup_path, error_message}
        """
        from backend.src.utils.test_isolation import guard_write

        error = guard_write("写入 extra_model_paths.yaml")
        if error:
            return {"success": False, "error_message": error}
        try:
            import shutil
            from datetime import datetime
            import yaml as _yaml
            
            if not comfyui_path:
                return {
                    "success": False,
                    "error_code": "PATH_REQUIRED",
                    "error_message": "未配置 ComfyUI 路径"
                }
            
            # 语法校验：空内容视为清空，允许通过
            if content and content.strip():
                try:
                    _yaml.safe_load(content)
                except Exception as e:
                    return {
                        "success": False,
                        "error_code": "INVALID_YAML",
                        "error_message": f"YAML 格式错误: {e}"
                    }
            
            yaml_path = Path(comfyui_path) / "extra_model_paths.yaml"
            backup_path = None
            
            if yaml_path.exists():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                backup_path = yaml_path.with_name(f"extra_model_paths.yaml.bak_{stamp}")
                shutil.copy2(yaml_path, backup_path)
            
            yaml_path.write_text(content, encoding="utf-8")
            
            return {
                "success": True,
                "path": str(yaml_path),
                "backup_path": str(backup_path) if backup_path else None
            }
        except Exception as e:
            logger.error(f"[write_model_paths_yaml] 写入失败: {e}")
            return {
                "success": False,
                "error_code": "WRITE_FAILED",
                "error_message": str(e)
            }

    def detect_model_paths_structure(self, path):
        """
        检测目录结构，识别模型路径配置
        
        Args:
            path: 要检测的目录路径
            
        Returns:
            dict: {
                "success": True,
                "is_comfyui_style": bool,
                "detected_paths": {...}
            }
        """
        return self._environment_controller.detect_model_paths_structure(path)

    def get_launch_args(self, env_id):
        """
        获取启动参数列表
        
        Args:
            env_id: 环境 ID
            
        Returns:
            dict: 启动参数列表
        """
        return self._environment_controller.get_launch_args(env_id)

    def export_preset(self, env_id, name, description="", vram_requirement="N/A"):
        """
        导出当前环境配置为预设
        
        Args:
            env_id: 环境 ID
            name: 预设名称
            description: 预设描述
            vram_requirement: 显存需求
            
        Returns:
            dict: 操作结果
        """
        
        return self._environment_controller.export_preset(env_id, name, description, vram_requirement)

    def import_preset(self, preset_data, env_id):
        """
        从预设数据导入配置到环境
        
        Args:
            preset_data: 预设数据字典
            env_id: 目标环境 ID
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.import_preset(preset_data, env_id)

    def create_custom_preset(self, env_id, preset_id=None, name="用户预设", description=""):
        """
        创建用户预设
        
        Args:
            env_id: 源环境 ID
            preset_id: 预设 ID，可选（不提供则自动生成）
            name: 预设名称
            description: 预设描述
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.create_custom_preset(env_id, preset_id, name, description)

    def delete_custom_preset(self, preset_id):
        """
        删除用户预设
        
        Args:
            preset_id: 预设 ID
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.delete_custom_preset(preset_id)

    def update_custom_preset(self, preset_id, updates):
        """
        更新用户预设
        
        Args:
            preset_id: 预设 ID
            updates: 更新字段字典（name, description, config 等）
            
        Returns:
            dict: 操作结果
        """
        return self._environment_controller.update_custom_preset(preset_id, updates)

    def get_preset_details(self, preset_id):
        """
        获取预设详细信息
        
        Args:
            preset_id: 预设 ID
            
        Returns:
            dict: 预设详情
        """
        return self._environment_controller.get_preset_details(preset_id)

    def get_all_presets(self):
        """
        获取所有预设列表（包含索引信息）
        
        Returns:
            dict: 预设列表
        """
        return self._environment_controller.get_all_presets()

    def validate_config(self, config):
        """
        验证配置的完整性和正确性
        
        Args:
            config: 配置字典
            
        Returns:
            dict: 验证结果 {is_valid, errors, warnings}
        """
        from backend.src.core.env.config_validator import ConfigValidator
        
        try:
            # 根据配置类型选择验证方法
            if 'acceleration' in config or 'general' in config:
                # 环境配置
                result = ConfigValidator.validate_environment_config(config)
            elif 'config' in config and 'id' in config:
                # 预设配置
                result = ConfigValidator.validate_preset_config(config)
            elif all(k in config for k in ['vram_mode', 'use_cpu', 'unet_precision']):
                # 加速配置
                result = ConfigValidator.validate_acceleration_config(config)
            elif 'comfyui_path' in config and 'python_path' in config:
                # 通用配置
                result = ConfigValidator.validate_general_config(config)
            else:
                result = {
                    "is_valid": False,
                    "errors": ["无法识别的配置类型"],
                    "warnings": []
                }
            
            return {"success": True, "data": result}
        except Exception as e:
            return {"success": False, "error_message": str(e)}

    def get_config_version_info(self):
        """
        获取配置版本信息
        
        Returns:
            dict: 版本信息
        """
        from backend.src.core.env.config_version_manager import get_config_version_info
        
        return {"success": True, "data": get_config_version_info()}

    def migrate_config(self, config, from_version=None, to_version=None):
        """
        迁移配置到指定版本
        
        Args:
            config: 要迁移的配置
            from_version: 源版本（可选）
            to_version: 目标版本（可选，默认为当前版本）
            
        Returns:
            dict: 迁移结果 {config, logs}
        """
        from backend.src.core.env.config_version_manager import ConfigVersionManager
        
        try:
            migrated_config, logs = ConfigVersionManager.migrate_config(
                config, from_version, to_version
            )
            return {
                "success": True,
                "data": {
                    "config": migrated_config,
                    "logs": logs
                }
            }
        except Exception as e:
            return {"success": False, "error_message": str(e)}

    def upgrade_config_to_latest(self, config):
        """
        升级配置到最新版本
        
        Args:
            config: 要升级的配置
            
        Returns:
            dict: 升级结果 {config, logs}
        """
        from backend.src.core.env.config_version_manager import ConfigVersionManager
        
        try:
            migrated_config, logs = ConfigVersionManager.upgrade_to_latest(config)
            return {
                "success": True,
                "data": {
                    "config": migrated_config,
                    "logs": logs
                }
            }
        except Exception as e:
            return {"success": False, "error_message": str(e)}

    def transform_config_to_frontend(self, config):
        """
        将后端配置（snake_case）转换为前端配置（camelCase）
        
        Args:
            config: 后端配置字典
            
        Returns:
            dict: 前端配置字典
        """
        from backend.src.core.env.config_transformer import ConfigTransformer
        
        return {
            "success": True,
            "data": ConfigTransformer.backend_to_frontend(config)
        }

    def transform_config_to_backend(self, config):
        """
        将前端配置（camelCase）转换为后端配置（snake_case）
        
        Args:
            config: 前端配置字典
            
        Returns:
            dict: 后端配置字典
        """
        from backend.src.core.env.config_transformer import ConfigTransformer
        
        return {
            "success": True,
            "data": ConfigTransformer.frontend_to_backend(config)
        }

    def list_log_files(self):
        """
        列出所有历史日志文件
        
        Returns:
            dict: 日志文件列表
        """
        try:
            from pathlib import Path
            import os
            import sys
            
            # 获取日志目录（机器级用户数据根）
            from backend.src.utils.paths import get_log_dir
            logs_dir = get_log_dir("comfyui")
            
            if not logs_dir.exists():
                return {
                    "success": True,
                    "log_files": []
                }
            
            # 获取所有日志文件
            log_files = []
            for file_path in logs_dir.glob("comfyui_*.log"):
                stat = os.stat(file_path)
                log_files.append({
                    "path": str(file_path),
                    "name": file_path.name,
                    "size": stat.st_size,
                    "created_time": datetime.fromtimestamp(stat.st_ctime).strftime('%Y-%m-%d %H:%M:%S'),
                    "modified_time": datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M:%S')
                })
            
            # 按创建时间倒序排序
            log_files.sort(key=lambda x: x['created_time'], reverse=True)
            
            return {
                "success": True,
                "log_files": log_files
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def get_versions(self, version_type='stable', page=1, page_size=20, branch=None, force_refresh=False):
        """
        获取版本列表（支持增量获取）
        
        Args:
            version_type: 版本类型 ('stable' 或 'dev')
            page: 页码
            page_size: 每页数量
            branch: 指定分支名称（可选）
            force_refresh: 是否强制全量刷新
            
        Returns:
            dict: 版本列表响应
        """
        return self._version_controller.get_versions(version_type, page, page_size, branch, force_refresh)

    def get_current_version(self):
        """
        获取当前版本信息
        
        Returns:
            dict: 当前版本信息
        """
        return self._version_controller.get_current_version()

    def get_remote_info(self):
        """
        获取远端信息
        
        Returns:
            dict: 远端信息
        """
        return self._version_controller.get_remote_info()

    def switch_version(self, version_id, version_type, force=False):
        """
        切换版本
        
        Args:
            version_id: 版本 ID (commit hash)
            version_type: 版本类型 ('stable' 或 'dev')
            force: 是否强制切换（忽略本地修改）
            
        Returns:
            dict: 切换结果
        """
        return self._version_controller.switch_version(version_id, version_type, force)

    def rollback_version(self, commit_hash):
        """
        回退到指定版本
        
        Args:
            commit_hash: 目标 commit hash
            
        Returns:
            dict: 回退结果
        """
        return self._version_controller.rollback_version(commit_hash)

    def update_dependencies(self):
        """
        更新依赖
        
        Returns:
            dict: 更新结果
        """
        return self._version_controller.update_dependencies()

    def get_dependency_update_log(self):
        """
        读取当前（或最近一次）依赖更新的日志内容（供版本切换弹窗实时显示）
        
        Returns:
            dict: {"success": bool, "content": str, "log_file": str | None}
        """
        return self._version_controller.get_dependency_update_log()

    def restart_process(self):
        """
        重启进程
        
        Returns:
            dict: 重启结果
        """
        return self._version_controller.restart_process()

    def check_process_status(self):
        """
        检查进程状态
        
        Returns:
            dict: 进程状态
        """
        return self._version_controller.check_process_status()

    def update_remote_url(self, url):
        """
        更新远端地址
        
        Args:
            url: 远端仓库地址
            
        Returns:
            dict: 更新结果
        """
        return self._version_controller.update_remote_url(url)

    def fix_git_ownership(self):
        """
        修复 Git 所有权问题
        
        Returns:
            dict: 修复结果
        """
        return self._version_controller.fix_git_ownership()

    def get_branches(self):
        """
        获取分支列表
        
        Returns:
            dict: 分支列表响应
        """
        return self._version_controller.get_branches()

    def switch_branch(self, branch_name):
        """
        切换分支
        
        Args:
            branch_name: 分支名称
            
        Returns:
            dict: 切换结果
        """
        return self._version_controller.switch_branch(branch_name)

    def kill_process(self, pid: int) -> Dict:
        """
        终止指定进程
        
        调用 ProcessDetector.kill_process 终止指定 PID 的进程。
        
        Args:
            pid: 进程 ID
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "error": str  # 错误信息（如果失败）
            }
        """
        try:
            from backend.src.core.process.process_detector import ProcessDetector
            
            # 调用 ProcessDetector 的静态方法终止进程
            result = ProcessDetector.kill_process(pid)
            
            return result
            
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"终止进程 {pid} 时发生异常: {e}", exc_info=True)
            
            return {
                "success": False,
                "message": f"终止进程 {pid} 时发生异常",
                "error": str(e)
            }

    def get_geek_presets(self):
        """
        获取所有极客模式预设
        
        Returns:
            dict: 包含预设列表的字典
        """
        try:
            from backend.src.core.env.geek_mode_manager import GeekModeManager
            manager = GeekModeManager()
            presets = manager.get_all_presets()
            
            return {
                "success": True,
                "data": presets
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def get_geek_preset(self, preset_id: str):
        """
        获取指定极客模式预设
        
        Args:
            preset_id: 预设ID
            
        Returns:
            dict: 包含预设数据的字典
        """
        try:
            from backend.src.core.env.geek_mode_manager import GeekModeManager
            manager = GeekModeManager()
            preset = manager.get_preset(preset_id)
            
            if preset:
                return {
                    "success": True,
                    "data": preset
                }
            else:
                return {
                    "success": False,
                    "error": "预设不存在"
                }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def create_geek_preset(self, name: str, description: str, args: str, preset_id: str = None):
        """
        创建极客模式预设
        
        Args:
            name: 预设名称
            description: 预设描述
            args: 启动参数（多行文本）
            preset_id: 预设ID（可选，如果不提供则自动生成）
            
        Returns:
            dict: 包含创建的预设数据的字典
        """
        try:
            from backend.src.core.env.geek_mode_manager import GeekModeManager
            manager = GeekModeManager()
            preset = manager.create_preset(name, description, args, preset_id)
            
            return {
                "success": True,
                "data": preset
            }
        except ValueError as e:
            return {
                "success": False,
                "error": str(e)
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"创建预设失败: {str(e)}"
            }

    def update_geek_preset(self, preset_id: str, name: str = None, description: str = None, args: str = None):
        """
        更新极客模式预设
        
        Args:
            preset_id: 预设ID
            name: 预设名称（可选）
            description: 预设描述（可选）
            args: 启动参数（可选）
            
        Returns:
            dict: 包含更新后的预设数据的字典
        """
        try:
            from backend.src.core.env.geek_mode_manager import GeekModeManager
            manager = GeekModeManager()
            preset = manager.update_preset(preset_id, name, description, args)
            
            return {
                "success": True,
                "data": preset
            }
        except FileNotFoundError as e:
            return {
                "success": False,
                "error": str(e)
            }
        except ValueError as e:
            return {
                "success": False,
                "error": str(e)
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"更新预设失败: {str(e)}"
            }

    def delete_geek_preset(self, preset_id: str):
        """
        删除极客模式预设
        
        Args:
            preset_id: 预设ID
            
        Returns:
            dict: 操作结果
        """
        try:
            from backend.src.core.env.geek_mode_manager import GeekModeManager
            manager = GeekModeManager()
            manager.delete_preset(preset_id)
            
            return {
                "success": True,
                "message": "预设删除成功"
            }
        except FileNotFoundError as e:
            return {
                "success": False,
                "error": str(e)
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"删除预设失败: {str(e)}"
            }

    def validate_geek_args(self, args: str):
        """
        验证极客模式参数
        
        Args:
            args: 启动参数（多行文本）
            
        Returns:
            dict: 验证结果
        """
        try:
            from backend.src.core.env.geek_mode_manager import GeekModeManager
            manager = GeekModeManager()
            is_valid, errors = manager.validate_args(args)
            
            return {
                "success": True,
                "data": {
                    "isValid": is_valid,
                    "errors": errors
                }
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def dependency_detect_cuda_version(self):
        """
        检测系统 CUDA 版本
        
        Returns:
            dict: {
                "success": bool,
                "cuda_version": str | None,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.detect_cuda_version()

    def dependency_fetch_pytorch_versions(self, cuda_version: str):
        """
        获取 PyTorch 可用版本列表
        
        Args:
            cuda_version: CUDA 版本
            
        Returns:
            dict: {
                "success": bool,
                "versions": list[str],
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.fetch_pytorch_versions(cuda_version)

    def dependency_install_pytorch(self, version: str, cuda_version: str, mirror_source: str = 'official'):
        """
        安装 PyTorch
        
        Args:
            version: PyTorch 版本
            cuda_version: CUDA 版本
            mirror_source: 镜像源 ('auto', 'official', 'tuna', 'bfsu', 'aliyun', 'tencent')
            
        Returns:
            dict: {
                "success": bool,
                "log_file": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.install_pytorch(version, cuda_version, mirror_source)

    def dependency_search_package(self, package_name: str, mirror_source: str = 'official'):
        """
        搜索 PyPI 包信息
        
        Args:
            package_name: 包名
            mirror_source: 镜像源 ('auto', 'official', 'tuna', 'bfsu', 'aliyun', 'tencent')
            
        Returns:
            dict: {
                "success": bool,
                "package_info": dict,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.search_package(package_name, mirror_source)

    def dependency_get_installed_version(self, package_name: str):
        """
        获取已安装包的版本
        
        Args:
            package_name: 包名
            
        Returns:
            dict: {
                "success": bool,
                "version": str | None,
                "installed": bool,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.get_installed_version(package_name)

    def dependency_fetch_package_versions(self, package_name: str, mirror_source: str = 'official'):
        """
        获取包的所有版本
        
        Args:
            package_name: 包名
            mirror_source: 镜像源 ('auto', 'official', 'tuna', 'bfsu', 'aliyun', 'tencent')
            
        Returns:
            dict: {
                "success": bool,
                "versions": list[str],
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.fetch_package_versions(package_name, mirror_source)

    def dependency_install_package(self, package_name: str, version: str, mode: str, mirror_source: str = 'official'):
        """
        安装包
        
        Args:
            package_name: 包名
            version: 版本
            mode: 安装模式 ('dry-run' 或 'install')
            mirror_source: 镜像源 ('auto', 'official', 'tuna', 'bfsu', 'aliyun', 'tencent')
            
        Returns:
            dict: {
                "success": bool,
                "log_file": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.install_package(package_name, version, mode, mirror_source)

    def dependency_uninstall_package(self, package_name: str):
        """
        卸载包
        
        Args:
            package_name: 包名
            
        Returns:
            dict: {
                "success": bool,
                "log_file": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.uninstall_package(package_name)

    def dependency_install_from_requirements(self, file_path: str, mode: str, mirror_source: str = 'official'):
        """
        从 requirements.txt 安装依赖
        
        Args:
            file_path: requirements.txt 文件路径
            mode: 安装模式 ('dry-run' 或 'install')
            mirror_source: 镜像源 ('auto', 'official', 'tuna', 'bfsu', 'aliyun', 'tencent')
            
        Returns:
            dict: {
                "success": bool,
                "log_file": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.install_from_requirements(file_path, mode, mirror_source)

    def dependency_select_file(self, file_types: str = 'all'):
        """
        打开文件选择对话框
        
        Args:
            file_types: 文件类型过滤 ('requirements', 'whl', 'all')
            
        Returns:
            dict: {
                "success": bool,
                "file_path": str,
                "file_type": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.select_file(file_types)

    def dependency_analyze_requirements_file(self, file_path: str):
        """
        分析 requirements.txt 文件中的依赖
        
        Args:
            file_path: requirements.txt 文件路径
            
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "total": int,
                    "installed": int,
                    "not_installed": int,
                    "conflicts": int,
                    "dependencies": [...]
                },
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.analyze_requirements_file(file_path)

    def dependency_install_whl(self, file_path: str):
        """
        安装 .whl 文件
        
        Args:
            file_path: .whl 文件路径
            
        Returns:
            dict: {
                "success": bool,
                "log_file": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.install_whl(file_path)

    def dependency_open_terminal(self):
        """
        打开终端并设置环境变量
        
        Returns:
            dict: {
                "success": bool,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.open_terminal()

    def dependency_detect_environment(self):
        """
        检测环境信息
        
        Returns:
            dict: {
                "success": bool,
                "env_info": dict,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.detect_environment()

    def dependency_analyze_logs_with_ai(self, logs: str, api_config_id: str = None):
        """
        使用 AI 分析日志
        
        Args:
            logs: 日志内容
            api_config_id: API 配置 ID（可选，如果为 None 则使用默认配置）
        
        Returns:
            dict: {
                "success": bool,
                "topic_id": str,  # 创建的话题 ID
                "error_message": str (可选)
            }
            
        注意：此方法会创建一个新话题并发送消息，流式响应通过 window.evaluate_js 发送到前端
        """
        return self._dependency_controller.analyze_logs_with_ai(logs, api_config_id)

    def dependency_scan_dependencies(self):
        """
        扫描 ComfyUI 核心和所有插件的依赖
        
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "core": list,
                    "plugins": dict
                },
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.scan_dependencies()

    def dependency_check_package_status(self, package_name: str):
        """
        检查单个包的安装状态
        
        Args:
            package_name: 包名
            
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "installed": bool,
                    "version": str | None,
                    "location": str | None
                },
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.check_package_status(package_name)

    def dependency_check_all_status(self, packages: list):
        """
        批量检查包的安装状态
        
        Args:
            packages: 包名列表
            
        Returns:
            dict: {
                "success": bool,
                "data": dict,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.check_all_status(packages)

    def dependency_get_plugins(self):
        """
        获取所有插件列表
        
        Returns:
            dict: {
                "success": bool,
                "data": list,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.get_plugins()

    def dependency_check_pipdeptree(self):
        """
        检查 pipdeptree 是否已安装
        
        Returns:
            dict: {
                "success": bool,
                "installed": bool,
                "version": str | None,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.check_pipdeptree()

    def dependency_install_pipdeptree(self):
        """
        安装 pipdeptree 工具
        
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.install_pipdeptree()

    def dependency_analyze_dependencies(self):
        """
        分析当前环境的依赖树和冲突
        
        Returns:
            dict: {
                "success": bool,
                "data": dict | None,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.analyze_dependencies()

    def dependency_fix_conflict(self, conflict_data: dict, mirror_source: str = 'official'):
        """
        修复单个依赖冲突
        
        Args:
            conflict_data: 冲突数据
            mirror_source: 镜像源
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.fix_conflict(conflict_data, mirror_source)

    def dependency_export_analysis_report(self, format: str, tree_data: list, conflicts_data: list):
        """
        导出依赖分析报告
        
        Args:
            format: 导出格式 ('json' 或 'markdown')
            tree_data: 依赖树数据
            conflicts_data: 冲突数据
            
        Returns:
            dict: {
                "success": bool,
                "file_path": str | None,
                "error_message": str (可选)
            }
        """
        return self._dependency_controller.export_analysis_report(format, tree_data, conflicts_data)

    def rescue_create_snapshot(self, name: str, backup_option: str, include_git: bool, note: str):
        """
        创建环境快照

        Args:
            name: 快照名称（1-50 字符）
            backup_option: 备份选项 "deps_only" | "plugins_only" | "all"
            include_git: 是否保留插件 .git 目录
            note: 备注信息（0-500 字符）

        Returns:
            dict: {success, snapshot_info, error_message}
        """
        return self._rescue_controller.rescue_create_snapshot(name, backup_option, include_git, note)

    def rescue_list_snapshots(self):
        """
        列出当前环境的所有快照

        Returns:
            dict: {success, snapshots[], error_message}
        """
        return self._rescue_controller.rescue_list_snapshots()

    def rescue_delete_snapshot(self, snapshot_path: str):
        """
        删除指定的快照文件

        Args:
            snapshot_path: 快照 zip 文件的路径

        Returns:
            dict: {success, error_message}
        """
        return self._rescue_controller.rescue_delete_snapshot(snapshot_path)

    def rescue_update_snapshot(self, snapshot_path: str, name: str, note: str):
        """
        更新快照元数据（name 和 note）

        Args:
            snapshot_path: 快照 zip 文件路径
            name: 新的快照名称（1-50 字符）
            note: 新的备注信息（0-500 字符）

        Returns:
            dict: {success, snapshot_info, error_message}
        """
        return self._rescue_controller.rescue_update_snapshot(snapshot_path, name, note)

    def rescue_compute_diff(self, snapshot_path: str):
        """
        计算当前环境与快照之间的差异

        Args:
            snapshot_path: 快照 zip 文件的路径

        Returns:
            dict: {success, diff_result, error_message}
        """
        return self._rescue_controller.rescue_compute_diff(snapshot_path)

    def rescue_smart_rollback(self, snapshot_path: str):
        """
        执行智能回滚（基于差异对比）

        Args:
            snapshot_path: 快照 zip 文件的路径

        Returns:
            dict: {success, report: {totalItems, succeeded, failed, failures[]}, error_message}
        """
        return self._rescue_controller.rescue_smart_rollback(snapshot_path)

    def rescue_direct_restore(self, snapshot_path: str, restore_mode: str):
        """
        执行直接恢复（覆盖式）

        Args:
            snapshot_path: 快照 zip 文件的路径
            restore_mode: 恢复模式 "deps_only" | "plugins_only" | "all"

        Returns:
            dict: {success, error_message}
        """
        return self._rescue_controller.rescue_direct_restore(snapshot_path, restore_mode)

    def start_async_dependencies_update(self):
        """
        启动异步依赖信息更新
        
        此方法在应用启动完成后调用，后台异步更新所有环境的依赖信息。
        只会执行一次，避免重复更新。
        
        Returns:
            dict: 操作结果
        """
        if self._dependencies_update_started:
            return {
                "success": False,
                "message": "异步更新已经启动"
            }
        
        self._dependencies_update_started = True
        
        def update_all_dependencies():
            """后台线程：更新所有环境的依赖信息"""
            try:
                # 获取所有环境
                result = self._environment_controller.manager.get_environments()
                if not result.get("success"):
                    return
                
                environments = result.get("environments", [])
                
                if not environments:
                    logger.info("[异步依赖更新] 没有环境需要更新")
                    return
                
                logger.info(f"[异步依赖更新] 开始更新 {len(environments)} 个环境的依赖信息")
                
                # 批量更新：先更新所有环境，不保存配置
                last_config_data = None
                success_count = 0
                
                for env in environments:
                    env_id = env.get("id")
                    
                    try:
                        # save_config=False：不立即保存，只更新内存中的数据
                        update_result = self._environment_controller.manager.update_dependencies(
                            env_id, 
                            save_config=False
                        )
                        
                        if update_result.get("success"):
                            # 保存最后一次更新的配置数据
                            last_config_data = update_result.get("config_data")
                            success_count += 1
                            logger.debug(f"[异步依赖更新] 环境 {env_id} 依赖信息已更新")
                        else:
                            logger.warning(f"[异步依赖更新] 环境 {env_id} 更新失败: {update_result.get('error_message')}")
                    except Exception as e:
                        logger.error(f"[异步依赖更新] 环境 {env_id} 更新异常: {e}")
                
                # 统一保存配置（只保存一次）
                if last_config_data and success_count > 0:
                    try:
                        self._environment_controller.manager.config_manager.save_config(last_config_data)
                        logger.info(f"[异步依赖更新] 完成！成功更新 {success_count}/{len(environments)} 个环境，配置已保存")
                    except Exception as e:
                        logger.error(f"[异步依赖更新] 保存配置失败: {e}")
                else:
                    logger.warning(f"[异步依赖更新] 没有成功更新任何环境")
                
            except Exception as e:
                logger.error(f"[异步依赖更新] 批量更新失败: {e}")
                import traceback
                logger.error(traceback.format_exc())
        
        # 启动后台线程
        thread = threading.Thread(target=update_all_dependencies, daemon=True)
        thread.start()
        
        return {
            "success": True,
            "message": "异步依赖信息更新已启动"
        }

    def get_current_log_file(self):
        """
        获取当前日志文件路径
        
        Returns:
            dict: 日志文件路径
        """
        try:
            self._init_process_manager()
            
            log_file_path = self._comfyui_process.get_log_file_path()
            
            return {
                "success": True,
                "log_file_path": log_file_path
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def read_log_file(self, file_path: str = None):
        """
        读取日志文件内容
        
        Args:
            file_path: 日志文件路径（可选，默认读取当前日志文件）
            
        Returns:
            dict: 日志文件内容
        """
        try:
            self._init_process_manager()
            
            # 如果没有指定文件路径，使用当前日志文件
            if not file_path:
                file_path = self._comfyui_process.get_log_file_path()
            
            if not file_path:
                return {
                    "success": False,
                    "error": "没有可用的日志文件"
                }
            
            # 读取文件内容
            from pathlib import Path
            log_path = Path(file_path)
            
            if not log_path.exists():
                return {
                    "success": False,
                    "error": f"日志文件不存在: {file_path}"
                }
            
            with open(log_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            return {
                "success": True,
                "content": content,
                "file_path": file_path
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def start_comfyui(self, env_id):
        """
        启动 ComfyUI
        
        Args:
            env_id: 环境 ID
            
        Returns:
            dict: 操作结果
        """
        try:
            logger.debug(f'[start_comfyui] 开始启动 ComfyUI, env_id={env_id}')
            
            # 初始化进程管理器
            self._init_process_manager()
            logger.debug(f'[start_comfyui] 进程管理器初始化完成')
            
            # 检查是否已经在运行
            if self._comfyui_process.is_running:
                logger.debug(f'[start_comfyui] ComfyUI 已在运行中')
                return {
                    "success": False,
                    "error": "ComfyUI 已经在运行中"
                }
            
            # 获取环境配置
            logger.debug(f'[start_comfyui] 获取环境配置...')
            result = self._environment_controller.manager.get_environment(env_id)
            logger.debug(f'[start_comfyui] get_environment 返回: success={result.get("success")}')
            
            if not result.get("success"):
                error_msg = result.get("error_message", "环境不存在")
                logger.debug(f'[start_comfyui] 获取环境失败: {error_msg}')
                return {
                    "success": False,
                    "error": f"环境不存在: {error_msg}"
                }
            
            env = result.get("environment")
            logger.debug(f'[start_comfyui] environment 类型: {type(env).__name__}')
            logger.debug(f'[start_comfyui] environment keys: {list(env.keys()) if isinstance(env, dict) else "N/A"}')
            
            # 直接从 env 获取 general 和 acceleration（顶层字段）
            general = env.get("general", {})
            acceleration = env.get("acceleration", {})
            
            logger.debug(f'[start_comfyui] general keys: {list(general.keys())}')
            logger.debug(f'[start_comfyui] acceleration keys: {list(acceleration.keys())}')
            
            # 确保 acceleration 是字典类型（防止传递 EnvironmentConfig 对象）
            if not isinstance(acceleration, dict):
                logger.debug(f'[start_comfyui] acceleration 不是字典，尝试转换...')
                if hasattr(acceleration, 'to_dict'):
                    acceleration = acceleration.to_dict()
                else:
                    acceleration = {}
            
            # 获取路径（使用驼峰命名）
            python_path = general.get("pythonPath")
            comfyui_path = general.get("comfyuiPath")
            
            logger.debug(f'[start_comfyui] python_path: {python_path}')
            logger.debug(f'[start_comfyui] comfyui_path: {comfyui_path}')
            
            if not python_path or not comfyui_path:
                logger.debug(f'[start_comfyui] 路径配置不完整')
                return {
                    "success": False,
                    "error": "环境配置不完整，缺少 Python 或 ComfyUI 路径"
                }
            
            # 构建启动参数
            logger.debug(f'[start_comfyui] 构建启动参数...')
            args = self._build_launch_args(acceleration)
            
            # 补充模型路径配置
            model_path_configs = env.get('modelPathConfigs', [])
            if model_path_configs:
                has_extra_model_paths = any(
                    '--extra-model-paths-config' in str(a) for a in args
                )
                if not has_extra_model_paths:
                    # YAML 是保存环境时生成的，可能被用户手动删掉。
                    # 缺失时先尝试重新生成，避免 ComfyUI 因文件不存在直接退出。
                    if self._ensure_extra_model_paths_yaml(env_id, comfyui_path):
                        args.extend(["--extra-model-paths-config", "extra_model_paths.yaml"])
                    else:
                        logger.warning(
                            f'[start_comfyui] 环境 {env_id} 配置了模型路径但 YAML 无法生成，'
                            f'本次启动跳过 --extra-model-paths-config'
                        )
            
            logger.debug(f'[start_comfyui] 启动参数: {args}')
            
            # 准备环境配置（包含 advanced_env_vars, env_type, desktop_data_path）
            advanced_env_vars = env.get('advancedEnvVars', '')
            env_config = {
                'advanced_env_vars': advanced_env_vars,
                'env_type': env.get('envType', 'portable'),
                'desktop_data_path': env.get('desktopDataPath', ''),
                'acceleration': acceleration
            }
            logger.debug(f'[start_comfyui] env_type: {env.get("envType", "portable")}')
            logger.debug(f'[start_comfyui] desktop_data_path: {env.get("desktopDataPath", "")}')
            logger.debug(f'[start_comfyui] advanced_env_vars 长度: {len(advanced_env_vars)}')
            
            # 从设置中读取是否显示控制台窗口
            show_console_window = False
            try:
                settings_result = self._settings_manager.get_settings()
                if settings_result.get('success') and settings_result.get('settings'):
                    show_console_window = settings_result['settings'].get('general', {}).get('showConsoleWindow', False)
                    logger.debug(f'[start_comfyui] show_console_window: {show_console_window}')
            except Exception as e:
                logger.warning(f'读取控制台窗口设置失败: {e}')
            
            # 启动进程
            logger.debug(f'[start_comfyui] 调用 process.start()...')
            self._comfyui_process.env_id = env_id
            self._comfyui_process.start(python_path, comfyui_path, args, env_config, show_console_window)
            logger.debug(f'[start_comfyui] process.start() 调用成功')
            
            return {
                "success": True,
                "message": "ComfyUI 启动成功"
            }
            
        except Exception as e:
            import traceback
            logger.debug(f'[start_comfyui] 异常: {type(e).__name__}: {e}')
            logger.debug(f'[start_comfyui] 堆栈: {traceback.format_exc()}')
            return {
                "success": False,
                "error": str(e)
            }

    def stop_comfyui(self):
        """
        停止 ComfyUI
        
        支持停止由 Comfyui-Box 启动的进程，以及外部启动的 ComfyUI 进程
        
        Returns:
            dict: 操作结果
        """
        try:
            # 初始化进程管理器
            self._init_process_manager()
            
            # 首先检查是否是由 Comfyui-Box 启动的进程（进程正在运行）
            if self._comfyui_process.is_running and self._comfyui_process.process:
                # 停止由 Comfyui-Box 启动的进程
                self._comfyui_process.stop()
                return {
                    "success": True,
                    "message": "ComfyUI 已停止"
                }
            
            # 如果 Comfyui-Box 没有启动进程，检查是否有外部进程
            status = self._comfyui_process.get_status()
            port_available = status.get("port_available", False)
            
            # 如果端口可用，说明有外部进程在运行
            if port_available:
                external_pid = status.get("pid")
                if external_pid:
                    import psutil
                    try:
                        proc = psutil.Process(external_pid)
                        proc.terminate()
                        # 等待进程结束
                        try:
                            proc.wait(timeout=5)
                        except psutil.TimeoutExpired:
                            proc.kill()
                            proc.wait()
                        return {
                            "success": True,
                            "message": f"外部 ComfyUI 进程 (PID: {external_pid}) 已停止"
                        }
                    except psutil.NoSuchProcess:
                        return {
                            "success": False,
                            "error_message": "进程不存在"
                        }
                    except psutil.AccessDenied:
                        return {
                            "success": False,
                            "error_message": "权限不足，无法停止进程"
                        }
            
            # 没有运行中的进程
            return {
                "success": False,
                "error_message": "ComfyUI 未运行"
            }
            
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"停止 ComfyUI 失败: {e}", exc_info=True)
            return {
                "success": False,
                "error_message": str(e)
            }

    def get_comfyui_status(self):
        """
        获取 ComfyUI 运行状态
        
        Returns:
            dict: 运行状态
        """
        try:
            # 初始化进程管理器
            self._init_process_manager()
            
            status = self._comfyui_process.get_status()
            
            # 构建 URL
            port = status.get("port", 8188)
            url = f"http://127.0.0.1:{port}" if status.get("is_running", False) else None
            
            # 转换为前端期望的格式（驼峰命名）
            return {
                "success": True,
                "data": {
                    "isRunning": status.get("is_running", False),
                    "isExternal": status.get("is_external", False),
                    "pid": status.get("pid"),
                    "envId": status.get("env_id"),
                    "port": port,
                    "portAvailable": status.get("port_available", False),
                    "uptime": status.get("uptime", 0),
                    "url": url,
                    "wasStarted": status.get("was_started", False),
                    "exitCode": status.get("exit_code"),
                    "processAlive": status.get("process_alive", False)
                }
            }
            
        except Exception as e:
            return {
                "success": False,
                "data": {
                    "isRunning": False,
                    "pid": None,
                    "envId": None,
                    "port": 8188,
                    "portAvailable": False,
                    "uptime": 0,
                    "url": None
                },
                "error_message": str(e)
            }

    def check_comfyui_processes(self):
        """
        检查系统中的 ComfyUI 进程
        
        扫描系统中不受当前应用管理的 ComfyUI 进程，并检测端口冲突。
        
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "processes": List[Dict],  # 不受管理的进程列表
                    "has_conflict": bool,      # 是否存在端口冲突
                    "target_port": int         # 目标端口
                },
                "error": str  # 错误信息（如果失败）
            }
        """
        try:
            from backend.src.core.process.process_detector import ProcessDetector
            import logging
            logger = logging.getLogger(__name__)
            
            # 获取当前管理的进程 PID（如果存在）
            managed_pid = None
            if self._comfyui_process:
                if self._comfyui_process.process:
                    managed_pid = self._comfyui_process.process.pid
            
            logger.info(f"[check_comfyui_processes] 开始检测，管理的 PID: {managed_pid}")
            
            # 初始化进程检测器
            detector = ProcessDetector(managed_pid=managed_pid)
            
            # 扫描系统中的 ComfyUI 进程
            processes = detector.scan_comfyui_processes()
            
            logger.info(f"[check_comfyui_processes] 检测到 {len(processes)} 个不受管理的进程")
            for proc in processes:
                logger.info(f"  - PID: {proc['pid']}, 端口: {proc['port']}, 路径: {proc['cwd']}")
            
            # 获取目标端口（从当前环境配置）
            target_port = 8188  # 默认端口
            
            try:
                # 尝试从当前环境配置中获取端口
                current_env = self._environment_controller.manager.get_current_environment()
                if current_env:
                    # current_env 是 Environment 对象
                    config = current_env.config  # EnvironmentConfig 对象
                    if config and hasattr(config, 'acceleration'):
                        acceleration = config.acceleration  # AccelerationSettings 对象
                        if hasattr(acceleration, 'port') and acceleration.port:
                            target_port = acceleration.port
            except Exception as e:
                # 获取端口配置失败，使用默认端口
                logger.warning(f"获取目标端口配置失败，使用默认端口 {target_port}: {e}")
            
            # 检测端口冲突
            has_conflict = detector.check_port_conflict(processes, target_port)
            
            logger.info(f"[check_comfyui_processes] 目标端口: {target_port}, 端口冲突: {has_conflict}")
            
            return {
                "success": True,
                "data": {
                    "processes": processes,
                    "has_conflict": has_conflict,
                    "target_port": target_port
                },
                "error": None
            }
            
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"检查 ComfyUI 进程时发生异常: {e}", exc_info=True)
            
            return {
                "success": False,
                "data": {
                    "processes": [],
                    "has_conflict": False,
                    "target_port": 8188
                },
                "error": str(e)
            }

    def rescue_check_process(self):
        """
        检查 ComfyUI 进程是否正在运行

        Returns:
            dict: {"running": bool}
        """
        # 确保进程管理器已初始化并注入
        self._init_process_manager()
        return self._rescue_controller.rescue_check_process()

    def _init_process_manager(self):
        """初始化进程管理器（延迟初始化）"""
        if self._comfyui_process is None:
            from backend.src.core.process.comfyui_process import ComfyUIProcess
            self._comfyui_process = ComfyUIProcess(self._window)
            # 将进程实例传递给版本控制器
            self._version_controller.set_comfyui_process(self._comfyui_process)
            # 将进程实例传递给救援模式控制器
            self._rescue_controller.set_process_manager(self._comfyui_process)

    def _build_launch_args(self, acceleration_config):
        """
        根据加速配置构建启动参数
        
        Args:
            acceleration_config: 加速配置字典
            
        Returns:
            list: 启动参数列表
        """
        from backend.src.core.env.launch_args_builder import LaunchArgsBuilder
        builder = LaunchArgsBuilder()
        return builder.build_args_from_dict(acceleration_config)

    def _ensure_extra_model_paths_yaml(self, env_id, comfyui_path):
        """
        确保 ComfyUI 根目录下存在 extra_model_paths.yaml

        文件已存在时直接返回；缺失时按当前环境配置重新生成一份。
        生成失败不抛异常，由调用方决定降级策略。

        Args:
            env_id: 环境 ID
            comfyui_path: ComfyUI 根目录

        Returns:
            bool: 文件是否可用
        """
        try:
            from pathlib import Path
            yaml_path = Path(comfyui_path) / "extra_model_paths.yaml"
            if yaml_path.exists():
                return True

            from backend.src.core.env.model_path_manager import ModelPathManager
            manager = ModelPathManager(self._environment_controller.manager)
            result = manager.generate_yaml(env_id)
            if not result.get("success"):
                logger.warning(
                    f'[start_comfyui] 重新生成 extra_model_paths.yaml 失败: '
                    f'{result.get("error_message", "未知错误")}'
                )
                return False

            return yaml_path.exists()
        except Exception as e:
            logger.warning(f'[start_comfyui] 校验 extra_model_paths.yaml 异常: {e}')
            return False
