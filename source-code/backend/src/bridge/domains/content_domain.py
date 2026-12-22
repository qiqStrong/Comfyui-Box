"""
内容资源领域 API（bridge/domains/content_domain.py）

层级：Api（组合根）← routes 路由 Mixin → 领域模块 → 能力组（方法）
单一维度：按业务能力归属划分。

能力组：
- 工作流配置与文件夹：workflow_* / get_workflows / get_workflow_folders / ...
- LoRA：lora_*（配置、扫描路径、模型、文件夹、预览）
- 提示词库与分类：prompt_* / category_*
- 节点映射与本地扫描：initialize_node_type_map_async / get_node_type_map / scan_local_nodes / ...
- 资产库与 NSFW：gallery_*
"""

from typing import Optional

from backend.src.utils.logger import app_logger as logger


class ContentDomain:
    def __init__(
        self,
        *,
        environment_controller,
        workflow_config_manager,
        lora_config_manager,
        workflow_controller,
        prompt_library_controller,
        gallery_controller,
    ):
        self._environment_controller = environment_controller
        self._workflow_config_manager = workflow_config_manager
        self._lora_config_manager = lora_config_manager
        self._workflow_controller = workflow_controller
        self._prompt_library_controller = prompt_library_controller
        self._gallery_controller = gallery_controller
        self._window = None
        self._node_map_init_started = False
        self._lora_pull_scanner = None

    def _set_window(self, window):
        """注入主窗口引用（供需要前端回调的方法使用）。"""
        self._window = window

    def workflow_get_config(self):
        """
        获取工作流配置
        
        Returns:
            dict: {
                "success": bool,
                "config": dict
            }
        """
        return self._workflow_config_manager.get_config()

    def workflow_update_config(self, updates: dict):
        """
        更新工作流配置
        
        Args:
            updates: 要更新的配置项
            
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        result = self._workflow_config_manager.update_config(updates)
        if result.get("success"):
            self._workflow_controller.reset_initialization()
        return result

    def workflow_set_env_path(self, env_id: str, path: str):
        """
        设置指定环境的工作流目录
        
        Args:
            env_id: 环境 ID
            path: 工作流目录路径
            
        Returns:
            dict: {"success": bool, "message": str}
        """
        result = self._workflow_config_manager.set_env_path(env_id, path)
        if result.get("success"):
            current_env = self._environment_controller.manager.get_current_environment()
            if current_env and current_env.id == env_id:
                self._workflow_controller.reset_initialization()
        return result

    def workflow_set_global_path(self, path: str):
        """
        设置全局工作流目录
        
        Args:
            path: 全局工作流目录路径
            
        Returns:
            dict: {"success": bool, "message": str}
        """
        result = self._workflow_config_manager.set_global_path(path)
        if result.get("success"):
            self._workflow_controller.reset_initialization()
        return result

    def workflow_set_use_global_path(self, use_global: bool):
        """
        设置是否使用全局工作流目录
        
        Args:
            use_global: 是否使用全局目录
            
        Returns:
            dict: {"success": bool, "message": str}
        """
        result = self._workflow_config_manager.set_use_global_path(use_global)
        if result.get("success"):
            self._workflow_controller.reset_initialization()
        return result

    def workflow_remove_env_path(self, env_id: str):
        """
        移除指定环境的工作流目录配置
        
        Args:
            env_id: 环境 ID
            
        Returns:
            dict: {"success": bool, "message": str}
        """
        return self._workflow_config_manager.remove_env_path(env_id)

    def workflow_initialize_all_env_paths(self):
        """
        初始化所有环境的工作流目录配置
        
        Returns:
            dict: {"success": bool, "message": str}
        """
        env_result = self._environment_controller.get_environments()
        environments = env_result.get("environments", [])
        return self._workflow_config_manager.initialize_all_env_paths(environments)

    def lora_get_config(self):
        """
        获取 LoRA 完整配置
        
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.get_config()

    def lora_update_config(self, updates: dict):
        """
        更新 LoRA 配置
        
        Args:
            updates: 要更新的配置项
            
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.update_config(updates)

    def lora_reset_config(self):
        """
        重置 LoRA 配置为默认值
        
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._lora_config_manager.reset_config()

    def lora_get_civitai_config(self):
        """
        获取 Civitai 配置
        
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.get_civitai_config()

    def lora_update_civitai_config(self, updates: dict):
        """
        更新 Civitai 配置
        
        Args:
            updates: 要更新的配置项（api_key, enabled, auto_sync, sync_interval_hours）
            
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.update_civitai_config(updates)

    def lora_set_civitai_api_key(self, api_key: str):
        """
        设置 Civitai API Key
        
        Args:
            api_key: API Key 字符串
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._lora_config_manager.set_civitai_api_key(api_key)

    def lora_get_scan_paths(self):
        """
        获取扫描路径列表
        
        Returns:
            dict: {
                "success": bool,
                "paths": list,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.get_scan_paths()

    def lora_add_scan_path(self, path: str, name: str = None, category: str = None):
        """
        添加扫描路径
        
        Args:
            path: 文件夹路径
            name: 路径名称（可选）
            category: 分类（可选）
            
        Returns:
            dict: {
                "success": bool,
                "path": dict,
                "message": str
            }
        """
        return self._lora_config_manager.add_scan_path(path, name, category)

    def lora_update_scan_path(self, path_id: str, updates: dict):
        """
        更新扫描路径
        
        Args:
            path_id: 路径 ID
            updates: 要更新的字段
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._lora_config_manager.update_scan_path(path_id, updates)

    def lora_remove_scan_path(self, path_id: str):
        """
        删除扫描路径
        
        Args:
            path_id: 路径 ID
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._lora_config_manager.remove_scan_path(path_id)

    def lora_get_categories(self):
        """
        获取分类列表
        
        Returns:
            dict: {
                "success": bool,
                "categories": list,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.get_categories()

    def lora_add_category(self, name: str, id: str = None):
        """
        添加分类
        
        Args:
            name: 分类名称
            id: 分类 ID（可选，默认使用 name 的小写形式）
            
        Returns:
            dict: {
                "success": bool,
                "category": dict,
                "message": str
            }
        """
        return self._lora_config_manager.add_category(name, id)

    def lora_update_category(self, category_id: str, updates: dict):
        """
        更新分类
        
        Args:
            category_id: 分类 ID
            updates: 要更新的字段
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._lora_config_manager.update_category(category_id, updates)

    def lora_remove_category(self, category_id: str):
        """
        删除分类
        
        Args:
            category_id: 分类 ID
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        return self._lora_config_manager.remove_category(category_id)

    def lora_get_display_config(self):
        """
        获取显示配置
        
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.get_display_config()

    def lora_update_display_config(self, updates: dict):
        """
        更新显示配置
        
        Args:
            updates: 要更新的配置项
            
        Returns:
            dict: {
                "success": bool,
                "config": dict,
                "message": str (可选)
            }
        """
        return self._lora_config_manager.update_display_config(updates)

    def lora_sync_models(self):
        """
        同步本地 LoRA 模型（增量更新）
        
        扫描配置的路径，更新模型列表数据。
        
        Returns:
            dict: {
                "success": bool,
                "result": {
                    "added": int,
                    "updated": int,
                    "removed": int,
                    "unchanged": int
                },
                "total": int,
                "models": list
            }
        """
        from backend.src.core.lora import LoraScanner
        
        config_result = self._lora_config_manager.get_scan_paths()
        scan_paths = config_result.get("paths", [])
        
        # 合并 ComfyUI 默认 loras 目录与 extra_model_paths.yaml 扩展的 loras 目录，
        # 否则通过 extra_model_paths.yaml 共享的 LoRA 在管理页里完全不可见
        try:
            from backend.src.core.lora.path_resolver import build_scan_paths
            
            current_env = self._environment_controller.manager.get_current_environment()
            if current_env:
                comfyui_path = current_env.config.general.comfyui_path
                extra_yaml = current_env.config.acceleration.extra_model_paths_config or None
                scan_paths = build_scan_paths(scan_paths, comfyui_path, extra_yaml)
        except Exception as e:
            logger.warning(f"[lora_sync_models] 合并扩展 LoRA 路径失败，使用原有路径: {e}")
        
        scanner = LoraScanner()
        return scanner.sync_models(scan_paths)

    def lora_stop_pull(self):
        """
        停止从 Civitai 拉取模型信息
        
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        scanner = self._lora_pull_scanner
        if scanner is not None:
            scanner.stop_pull()
        return {
            "success": True,
            "message": "已发送停止信号"
        }

    def lora_get_pull_status(self):
        """
        获取当前拉取状态
        
        Returns:
            dict: {
                "success": bool,
                "pulling": bool,
                "stopping": bool,
                "progress": {
                    "stage": str,
                    "current": int,
                    "total": int,
                    "message": str,
                    "modelData": dict | null
                } | null
            }
        """
        scanner = self._lora_pull_scanner
        return {
            "success": True,
            "pulling": bool(scanner and scanner.is_pulling()),
            "stopping": bool(scanner and scanner.is_stopping()),
            "progress": scanner.get_pull_progress() if scanner else None,
        }

    def lora_get_models(self):
        """
        获取所有 LoRA 模型数据
        
        Returns:
            dict: {
                "success": bool,
                "count": int,
                "models": list
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.get_models()

    def lora_update_model(self, model_id: str, updates: dict):
        """
        更新单个模型的信息
        
        Args:
            model_id: 模型 ID
            updates: 要更新的字段（如 tags, trigger_words, preview_url, notes 等）
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "model": dict (可选)
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.update_model(model_id, updates)

    def lora_batch_update_folder(self, model_ids: list, folder_id: str):
        """
        批量更新模型的 folder 字段
        
        Args:
            model_ids: 模型 ID 列表
            folder_id: 目标文件夹 ID（空字符串表示移除分组）
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "updated_count": int
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.batch_update_folder(model_ids, folder_id)

    def lora_delete_model(self, model_id: str):
        """
        从列表中删除模型（不删除实际文件）
        
        Args:
            model_id: 模型 ID
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.delete_model(model_id)

    def lora_rename_model(self, model_id: str, new_name: str):
        """
        重命名模型（修改文件名 + 更新 models.json）
        
        Args:
            model_id: 模型 ID
            new_name: 新的模型名称（不含后缀）
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "model": dict (可选),
                "old_path": str (可选),
                "new_path": str (可选)
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.rename_model(model_id, new_name)

    def lora_get_folders(self):
        """
        获取所有文件夹列表（用于左侧目录树）
        
        Returns:
            dict: {
                "success": bool,
                "folders": list
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.get_folders()

    def lora_get_categories_with_count(self):
        """
        获取分类及其模型数量
        
        Returns:
            dict: {
                "success": bool,
                "categories": dict  # {"category_id": count, ...}
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.get_categories_with_count()

    def lora_get_folder_structure(self):
        """
        获取文件夹结构（用于左侧导航树）
        
        Returns:
            dict: {
                "success": bool,
                "folders": list  # 文件夹树结构
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.get_folder_structure()

    def lora_sync_folder_structure(self):
        """
        同步文件夹结构
        
        Returns:
            dict: {
                "success": bool,
                "folders": list
            }
        """
        from backend.src.core.lora import LoraScanner
        
        config_result = self._lora_config_manager.get_scan_paths()
        scan_paths = config_result.get("paths", [])
        
        scanner = LoraScanner()
        return scanner.sync_folder_structure(scan_paths)

    def lora_create_folder(self, scan_path_id: str, folder_name: str, parent_folder_id: str = None):
        """
        在指定扫描路径下创建文件夹
        
        Args:
            scan_path_id: 扫描路径 ID（或路径本身）
            folder_name: 新文件夹名称
            parent_folder_id: 父文件夹 ID（可选）
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "folder": dict (可选)
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        result = scanner.create_folder(scan_path_id, folder_name, parent_folder_id)
        
        if result.get("success"):
            config_result = self._lora_config_manager.get_scan_paths()
            scan_paths = config_result.get("paths", [])
            scanner.sync_folder_structure(scan_paths)
        
        return result

    def lora_update_folder(self, folder_id: str, new_name: str = None, new_parent_id: str = None):
        """
        更新文件夹（重命名和/或移动）
        
        Args:
            folder_id: 文件夹 ID（相对路径）
            new_name: 新名称（可选）
            new_parent_id: 新父文件夹 ID（可选，空字符串表示移动到根目录）
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "folder": dict (可选)
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        result = scanner.update_folder(folder_id, new_name, new_parent_id)
        
        if result.get("success"):
            config_result = self._lora_config_manager.get_scan_paths()
            scan_paths = config_result.get("paths", [])
            scanner.sync_folder_structure(scan_paths)
        
        return result

    def lora_delete_folder(self, folder_id: str):
        """
        删除文件夹（仅支持空文件夹）
        
        Args:
            folder_id: 文件夹 ID（相对路径）
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        result = scanner.delete_folder(folder_id)
        
        if result.get("success"):
            config_result = self._lora_config_manager.get_scan_paths()
            scan_paths = config_result.get("paths", [])
            scanner.sync_folder_structure(scan_paths)
        
        return result

    def lora_upload_preview(self, model_id: str, file_data: list, filename: str):
        """
        上传模型预览图/视频（支持多个，追加模式）
        
        Args:
            model_id: 模型 ID
            file_data: 文件数据（列表形式，会被转换为 bytes）
            filename: 原始文件名
            
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "filename": str (可选)
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        file_bytes = bytes(file_data)
        return scanner.save_preview(model_id, file_bytes, filename)

    def lora_get_preview_list(self, model_id: str):
        """
        获取模型预览图文件列表
        
        Args:
            model_id: 模型 ID
            
        Returns:
            dict: {
                "success": bool,
                "files": list[str]
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        files = scanner.get_preview_list(model_id)
        return {
            "success": True,
            "files": files
        }

    def lora_delete_preview(self, model_id: str, filename: str = None):
        """
        删除模型预览图
        
        Args:
            model_id: 模型 ID
            filename: 文件名（可选，不指定则删除全部）
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        from backend.src.core.lora import LoraScanner
        
        scanner = LoraScanner()
        return scanner.delete_preview(model_id, filename)

    def lora_batch_export_previews(self, model_ids: list):
        """
        批量导出预览图到模型文件所在目录

        Args:
            model_ids: 模型 ID 列表

        Returns:
            dict: {
                "success": bool,
                "exported_count": int,
                "skipped_count": int,
                "failed_count": int,
                "details": list
            }
        """
        try:
            from backend.src.core.lora import LoraScanner

            scanner = LoraScanner()
            return scanner.batch_export_previews(model_ids)
        except Exception as e:
            logger.error(f"[API] 批量导出预览图异常: {e}")
            return {
                "success": False,
                "exported_count": 0,
                "skipped_count": 0,
                "failed_count": 0,
                "details": [],
                "message": f"批量导出失败: {str(e)}"
            }

    def prompt_get_all(self):
        """
        获取所有提示词
        
        Returns:
            dict: {
                "success": bool,
                "prompts": list[dict]
            }
        """
        return self._prompt_library_controller.prompt_get_all()

    def prompt_create(
        self,
        name: str,
        positive_prompt: str,
        category_id: str = "",
        negative_prompt: str = "",
        preview_image: str = "",
        remark: str = "",
        tags: list = None,
        params: dict = None,
        allow_empty_positive: bool = False
    ):
        """
        创建新提示词
        
        Args:
            name: 配方名称
            positive_prompt: 正向提示词
            category_id: 所属分类ID
            negative_prompt: 反向提示词
            preview_image: 预览图路径
            remark: 使用备注
            tags: 标签数组
            params: 生成参数 dict（model/sampler/scheduler/steps/cfg/seed/
                width/height/duration/asset_type/source_asset_id）
            allow_empty_positive: 允许正向提示词为空
            
        Returns:
            dict: {
                "success": bool,
                "prompt": dict | None,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.prompt_create(
            name, positive_prompt, category_id, negative_prompt, preview_image,
            remark, tags, params, allow_empty_positive
        )

    def prompt_update(
        self,
        prompt_id: str,
        name: str = None,
        positive_prompt: str = None,
        category_id: str = None,
        negative_prompt: str = None,
        preview_image: str = None,
        remark: str = None,
        tags: list = None,
        params: dict = None
    ):
        """
        更新提示词
        
        Args:
            prompt_id: 提示词ID
            其他参数为可选更新字段
            params: 生成参数 dict，数值字段传 None 表示清空
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.prompt_update(
            prompt_id, name, positive_prompt, category_id, negative_prompt,
            preview_image, remark, tags, params
        )

    def prompt_delete(self, prompt_id: str):
        """
        删除提示词
        
        Args:
            prompt_id: 提示词ID
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.prompt_delete(prompt_id)

    def prompt_batch_delete(self, prompt_ids: list):
        """
        批量删除提示词
        
        Args:
            prompt_ids: 提示词ID列表
            
        Returns:
            dict: {
                "success": bool,
                "deleted_count": int
            }
        """
        return self._prompt_library_controller.prompt_batch_delete(prompt_ids)

    def prompt_batch_move(self, prompt_ids: list, category_id: str):
        """
        批量移动提示词到指定分类
        
        Args:
            prompt_ids: 提示词ID列表
            category_id: 目标分类ID
            
        Returns:
            dict: {
                "success": bool,
                "moved_count": int
            }
        """
        return self._prompt_library_controller.prompt_batch_move(prompt_ids, category_id)

    def prompt_toggle_favorite(self, prompt_id: str):
        """
        切换提示词收藏状态
        
        Args:
            prompt_id: 提示词ID
            
        Returns:
            dict: {
                "success": bool,
                "is_favorite": bool
            }
        """
        return self._prompt_library_controller.prompt_toggle_favorite(prompt_id)

    def prompt_upload_image(self, file_data: list, filename: str = None):
        """
        上传预览图片
        
        Args:
            file_data: Base64 编码的图片数据（列表形式）
            filename: 原始文件名
            
        Returns:
            dict: {
                "success": bool,
                "image_path": str,
                "error_message": str (可选)
            }
        """
        # 将列表转换为字符串
        file_data_str = ''.join(chr(b) for b in file_data) if isinstance(file_data, list) else file_data
        return self._prompt_library_controller.prompt_upload_image(file_data_str, filename)

    def category_get_all(self):
        """
        获取所有分类
        
        Returns:
            dict: {
                "success": bool,
                "categories": list[dict]
            }
        """
        return self._prompt_library_controller.category_get_all()

    def category_create(self, name: str, icon: str = "folder", parent_id: str = None):
        """
        创建新分类
        
        Args:
            name: 分类名称
            icon: 图标名称
            parent_id: 父分类ID
            
        Returns:
            dict: {
                "success": bool,
                "category": dict | None,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.category_create(name, icon, parent_id)

    def category_update(self, category_id: str, name: str = None, icon: str = None, sort_order: int = None):
        """
        更新分类
        
        Args:
            category_id: 分类ID
            其他参数为可选更新字段
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.category_update(category_id, name, icon, sort_order)

    def category_move(self, category_id: str, parent_id: str = None, index: int = 0):
        """
        移动分类（换父级和/或排序）
        
        Args:
            category_id: 分类ID
            parent_id: 目标父分类ID，None 表示顶级
            index: 在目标同级列表中的插入位置
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.category_move(category_id, parent_id, index)

    def category_delete(self, category_id: str):
        """
        删除分类
        
        Args:
            category_id: 分类ID
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str (可选)
            }
        """
        return self._prompt_library_controller.category_delete(category_id)

    def prompt_export(self, prompt_ids: list = None):
        """
        导出提示词
        
        Args:
            prompt_ids: 要导出的提示词ID列表，为空则导出全部
            
        Returns:
            dict: {
                "success": bool,
                "data": dict
            }
        """
        return self._prompt_library_controller.prompt_export(prompt_ids)

    def prompt_import(self, data: dict, merge: bool = True):
        """
        导入提示词
        
        Args:
            data: 导入的数据
            merge: 是否合并模式
            
        Returns:
            dict: {
                "success": bool,
                "imported_count": int,
                "message": str
            }
        """
        return self._prompt_library_controller.prompt_import(data, merge)

    def get_workflows(self) -> dict:
        """
        获取工作流列表
        
        Returns:
            dict: {"success": bool, "workflows": list}
        """
        try:
            workflows = self._workflow_controller.get_workflows()
            return {"success": True, "workflows": workflows}
        except Exception as e:
            logger.error(f"获取工作流列表失败：{e}")
            return {"success": False, "error": str(e)}

    def get_workflow(self, filename: str) -> dict:
        """
        获取单个工作流详情
        
        Args:
            filename: 工作流文件名（相对路径）
            
        Returns:
            dict: {"success": bool, "workflow": dict}
        """
        try:
            workflow = self._workflow_controller.get_workflow(filename)
            if workflow:
                return {"success": True, "workflow": workflow}
            else:
                return {"success": False, "error": f"工作流不存在：{filename}"}
        except Exception as e:
            logger.error(f"获取工作流失败：{e}")
            return {"success": False, "error": str(e)}

    def delete_workflow(self, filename: str) -> dict:
        """
        删除工作流
        
        Args:
            filename: 工作流文件名（相对路径）
            
        Returns:
            dict: {"success": bool, "error": str}
        """
        try:
            result = self._workflow_controller.delete_workflow(filename)
            return {"success": True} if result else {"success": False, "error": "删除失败"}
        except Exception as e:
            logger.error(f"删除工作流失败：{e}")
            return {"success": False, "error": str(e)}

    def import_workflow(self, file_content: str, filename: str = None) -> dict:
        """
        导入工作流
        
        Args:
            file_content: 工作流 JSON 内容
            filename: 可选的文件名
            
        Returns:
            dict: {"success": bool, "workflow": dict, "error": str}
        """
        try:
            workflow = self._workflow_controller.import_workflow(file_content, filename)
            return {"success": True, "workflow": workflow} if workflow else {"success": False, "error": "导入失败"}
        except Exception as e:
            logger.error(f"导入工作流失败：{e}")
            return {"success": False, "error": str(e)}

    def export_workflow(self, filename: str) -> dict:
        """
        导出工作流
        
        Args:
            filename: 工作流文件名（相对路径）
            
        Returns:
            dict: {"success": bool, "content": str, "filename": str, "error": str}
        """
        try:
            content = self._workflow_controller.export_workflow(filename)
            if content:
                return {"success": True, "content": content, "filename": filename}
            else:
                return {"success": False, "error": "导出失败"}
        except Exception as e:
            logger.error(f"导出工作流失败：{e}")
            return {"success": False, "error": str(e)}

    def update_workflow_info(self, filename: str, info: dict) -> dict:
        """
        更新工作流信息
        
        Args:
            filename: 工作流文件名（相对路径）
            info: 更新信息（description, tags）
            
        Returns:
            dict: {"success": bool, "workflow": dict, "error": str}
        """
        try:
            # controller 返回 {"success": True, "workflow": dict}，直接透传即可
            result = self._workflow_controller.update_workflow_info(filename, info)
            return result if result else {"success": False, "error": "更新失败"}
        except Exception as e:
            logger.error(f"更新工作流信息失败：{e}")
            return {"success": False, "error": str(e)}

    def toggle_favorite(self, filename: str) -> dict:
        """
        切换收藏状态
        
        Args:
            filename: 工作流文件名（相对路径）
            
        Returns:
            dict: {"success": bool, "isFavorite": bool, "error": str}
        """
        try:
            is_favorite = self._workflow_controller.toggle_favorite(filename)
            return {"success": True, "isFavorite": is_favorite}
        except Exception as e:
            logger.error(f"切换收藏状态失败：{e}")
            return {"success": False, "error": str(e)}

    def get_workflow_folders(self) -> dict:
        """
        获取文件夹列表
        
        Returns:
            dict: {"success": bool, "folders": list}
        """
        try:
            folders = self._workflow_controller.get_folders()
            return {"success": True, "folders": folders}
        except Exception as e:
            logger.error(f"获取文件夹列表失败：{e}")
            return {"success": False, "error": str(e)}

    def create_workflow_folder(self, name: str, parent_id: str = None) -> dict:
        """
        创建文件夹
        
        Args:
            name: 文件夹名称
            parent_id: 父文件夹 ID
            
        Returns:
            dict: {"success": bool, "folder": dict, "error": str}
        """
        try:
            result = self._workflow_controller.create_folder(name, parent_id)
            if result.get("success"):
                return {"success": True, "folder": result.get("folder")}
            return {"success": False, "error": result.get("error", "创建失败")}
        except Exception as e:
            logger.error(f"创建文件夹失败：{e}")
            return {"success": False, "error": str(e)}

    def update_workflow_folder(self, folder_id: str, updates: dict) -> dict:
        """
        更新文件夹
        
        Args:
            folder_id: 文件夹 ID
            updates: 更新内容
            
        Returns:
            dict: {"success": bool, "folder": dict, "error": str}
        """
        try:
            result = self._workflow_controller.update_folder(folder_id, updates)
            if result.get("success"):
                return {"success": True, "folder": result.get("folder")}
            return {"success": False, "error": result.get("error", "更新失败")}
        except Exception as e:
            logger.error(f"更新文件夹失败：{e}")
            return {"success": False, "error": str(e)}

    def delete_workflow_folder(self, folder_id: str, move_contents_to_root: bool = False) -> dict:
        """
        删除文件夹
        
        Args:
            folder_id: 文件夹 ID
            move_contents_to_root: 为 True 时先把文件夹内的工作流移动到根目录再删除
            
        Returns:
            dict: {"success": bool, "error": str}
        """
        try:
            result = self._workflow_controller.delete_folder(folder_id, move_contents_to_root)
            if result.get("success"):
                return {"success": True}
            return {"success": False, "error": result.get("error", "删除失败")}
        except Exception as e:
            logger.error(f"删除文件夹失败：{e}")
            return {"success": False, "error": str(e)}

    def move_workflow_to_folder(self, filename: str, folder_id: str = None) -> dict:
        """
        移动工作流到文件夹
        
        Args:
            filename: 工作流文件名（相对路径）
            folder_id: 目标文件夹 ID（None 表示移到根目录）
            
        Returns:
            dict: {"success": bool, "workflow": dict, "error": str}
        """
        try:
            result = self._workflow_controller.move_to_folder(filename, folder_id)
            if result.get("success"):
                return {"success": True, "workflow": result.get("workflow")}
            return {"success": False, "error": result.get("error", "移动失败")}
        except Exception as e:
            logger.error(f"移动工作流失败：{e}")
            return {"success": False, "error": str(e)}

    def batch_move_workflows_to_folder(self, filenames: list, folder_id: str = None) -> dict:
        """
        批量移动工作流到文件夹
        
        Args:
            filenames: 工作流文件名列表（相对路径）
            folder_id: 目标文件夹 ID（None 表示移到根目录）
            
        Returns:
            dict: {"success": bool, "moved_count": int, "errors": list}
        """
        try:
            result = self._workflow_controller.batch_move_to_folder(filenames, folder_id)
            return result
        except Exception as e:
            logger.error(f"批量移动工作流失败：{e}")
            return {"success": False, "error": str(e), "moved_count": 0, "errors": []}

    def batch_toggle_workflow_favorite(self, filenames: list) -> dict:
        """
        批量切换工作流收藏状态
        
        Args:
            filenames: 工作流文件名列表
            
        Returns:
            dict: {"success": bool, "results": dict}
        """
        try:
            result = self._workflow_controller.batch_toggle_favorite(filenames)
            return result
        except Exception as e:
            logger.error(f"批量切换收藏失败：{e}")
            return {"success": False, "error": str(e), "results": {}}

    def batch_delete_workflows(self, filenames: list) -> dict:
        """
        批量删除工作流
        
        Args:
            filenames: 工作流文件名列表（相对路径）
            
        Returns:
            dict: {"success": bool, "deleted_count": int, "errors": list}
        """
        try:
            result = self._workflow_controller.batch_delete_workflows(filenames)
            return result
        except Exception as e:
            logger.error(f"批量删除工作流失败：{e}")
            return {"success": False, "error": str(e), "deleted_count": 0, "errors": []}

    def check_plugins_status(self, github_urls: list) -> dict:
        """
        检查插件安装状态
        
        Args:
            github_urls: 插件的 GitHub URL 列表
            
        Returns:
            dict: {"success": bool, "status": dict, "error": str}
        """
        try:
            result = self._workflow_controller.check_plugins_status(github_urls)
            # workflow_controller 已经返回了正确格式，直接返回
            return result
        except Exception as e:
            logger.error(f"检查插件状态失败：{e}")
            return {"success": False, "error": str(e)}

    def upload_workflow_preview(self, filename: str, image_data: str) -> dict:
        """
        上传预览图
        
        Args:
            filename: 工作流文件名（相对路径）
            image_data: Base64 编码的图片数据
            
        Returns:
            dict: {"success": bool, "previewPath": str, "error": str}
        """
        try:
            result = self._workflow_controller.upload_preview(filename, image_data)
            return result
        except Exception as e:
            logger.error(f"上传预览图失败：{e}")
            return {"success": False, "error": str(e)}

    def delete_workflow_preview(self, filename: str, preview_index: int) -> dict:
        """
        删除预览图
        
        Args:
            filename: 工作流文件名（相对路径）
            preview_index: 预览图索引
            
        Returns:
            dict: {"success": bool, "error": str}
        """
        try:
            result = self._workflow_controller.delete_preview(filename, preview_index)
            return result
        except Exception as e:
            logger.error(f"删除预览图失败：{e}")
            return {"success": False, "error": str(e)}

    def refresh_node_type_map(self) -> dict:
        """
        刷新节点类型到插件的映射表
        
        从远程获取最新的节点映射数据并更新缓存
        
        Returns:
            dict: {
                "success": bool,
                "data": {...},
                "error": str
            }
        """
        try:
            from backend.src.utils.node_mapper import node_mapper
            
            success = node_mapper.refresh()
            if success:
                data = node_mapper.get_cache_data()
                return {"success": True, "data": data}
            else:
                return {"success": False, "error": "刷新失败"}
                
        except Exception as e:
            logger.error(f"刷新节点类型映射表失败：{e}")
            return {"success": False, "error": str(e)}

    def scan_local_nodes(self, force: bool = False) -> dict:
        """
        扫描本地节点
        
        扫描当前 ComfyUI 环境的 custom_nodes 目录，识别所有 V1/V3/前端节点
        
        Args:
            force: 是否强制重新扫描（忽略缓存）
            
        Returns:
            dict: {
                "success": bool,
                "pluginCount": int,
                "nodeCount": int,
                "v1Count": int,
                "v3Count": int,
                "frontendCount": int,
                "elapsedSeconds": float,
                "error": str
            }
        """
        return self._workflow_controller.scan_local_nodes(force)

    def get_local_node_map(self) -> dict:
        """
        获取本地节点映射表
        
        返回本地扫描生成的节点到插件的映射表
        
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "version": int,
                    "timestamp": float,
                    "comfyuiPath": str,
                    "nodes": {node_type: {nodeType, githubUrl, pluginName}},
                    "plugins": {github_url: {githubUrl, v1Count, v3Count, frontendCount}}
                },
                "error": str
            }
        """
        return self._workflow_controller.get_local_node_map()

    def get_local_scan_status(self) -> dict:
        """
        获取本地扫描状态
        
        Returns:
            dict: {
                "success": bool,
                "initialized": bool,
                "hasCache": bool,
                "needsRescan": bool,
                "comfyuiPath": str,
                "error": str
            }
        """
        return self._workflow_controller.get_local_scan_status()

    def gallery_get_assets(self) -> dict:
        """获取资产列表"""
        return self._gallery_controller.gallery_get_assets()

    def gallery_get_asset(self, asset_id: str) -> dict:
        """获取单个资产详情"""
        return self._gallery_controller.gallery_get_asset(asset_id)

    def gallery_delete_asset(self, asset_id: str) -> dict:
        """删除资产（移动到系统回收站）"""
        return self._gallery_controller.gallery_delete_asset(asset_id)

    def gallery_batch_delete(self, asset_ids: list[str]) -> dict:
        """批量删除资产"""
        return self._gallery_controller.gallery_batch_delete(asset_ids)

    def gallery_toggle_favorite(self, asset_id: str) -> dict:
        """切换收藏状态"""
        return self._gallery_controller.gallery_toggle_favorite(asset_id)

    def gallery_batch_favorite(self, asset_ids: list[str], favorite: bool) -> dict:
        """批量设置收藏状态"""
        return self._gallery_controller.gallery_batch_favorite(asset_ids, favorite)

    def gallery_get_settings(self) -> dict:
        """获取设置"""
        return self._gallery_controller.gallery_get_settings()

    def gallery_save_settings(self, library_path: str = None) -> dict:
        """保存设置"""
        return self._gallery_controller.gallery_save_settings(library_path)

    def gallery_scan(self, library_path: str = None) -> dict:
        """扫描资产库目录"""
        return self._gallery_controller.gallery_scan(library_path)

    def gallery_incremental_scan(self, library_path: str = None) -> dict:
        """增量扫描资产库目录"""
        return self._gallery_controller.gallery_incremental_scan(library_path)

    def gallery_get_workflow(self, asset_id: str) -> dict:
        """获取资产的工作流 JSON"""
        return self._gallery_controller.gallery_get_workflow(asset_id)

    def gallery_export_workflow(self, asset_id: str) -> dict:
        """
        导出工作流到工作流库
        
        导出到当前环境的工作流库目录（ComfyUI/user/default/workflows）
        """
        try:
            result = self._gallery_controller.gallery_get_workflow(asset_id)
            if not result.get("success"):
                return result
            
            workflow = result.get("workflow")
            if not workflow:
                return {"success": False, "error_message": "工作流数据为空"}
            
            from backend.src.gallery.storage import gallery_storage
            asset = gallery_storage.get_asset_by_id(asset_id)
            if not asset:
                return {"success": False, "error_message": "资产不存在"}
            
            import json
            workflow_content = json.dumps(workflow, ensure_ascii=False, indent=2)
            
            from pathlib import Path
            filename = f"{Path(asset.filename).stem}.json"
            
            import_result = self._workflow_controller.import_workflow(workflow_content, filename)
            
            if import_result.get("success"):
                workflow_info = import_result.get("workflow", {})
                return {
                    "success": True,
                    "workflow_path": workflow_info.get("id"),
                    "workflow_name": workflow_info.get("name")
                }
            else:
                return {
                    "success": False,
                    "error_message": import_result.get("error", "导入工作流失败")
                }
                
        except Exception as e:
            logger.error(f"[API] 导出工作流到工作流库失败: {e}")
            return {"success": False, "error_message": str(e)}

    def gallery_export_workflow_to_path(self, asset_id: str, save_path: str) -> dict:
        """导出工作流到指定路径"""
        return self._gallery_controller.gallery_export_workflow_to_path(asset_id, save_path)

    def gallery_export_to_prompt_library(self, asset_id: str, force: bool = False) -> dict:
        """导出资产到提示词库

        Args:
            asset_id: 资产ID
            force: 资产未解析到提示词时仍要导入（只保留图片和参数）
        """
        return self._gallery_controller.gallery_export_to_prompt_library(asset_id, force)

    def gallery_open_location(self, asset_id: str) -> dict:
        """打开文件所在位置"""
        return self._gallery_controller.gallery_open_location(asset_id)

    def gallery_move_to_category(self, asset_ids: list[str], category_id: str = None) -> dict:
        """批量移动资产到分类"""
        return self._gallery_controller.gallery_move_to_category(asset_ids, category_id)

    def gallery_import(self, paths: list[str]) -> dict:
        """导入资产（文件/文件夹）"""
        return self._gallery_controller.gallery_import(paths)

    def gallery_export_zip(self, asset_ids: list[str]) -> dict:
        """导出选中资产为 ZIP"""
        return self._gallery_controller.gallery_export_zip(asset_ids)

    def gallery_get_categories(self) -> dict:
        """获取分类列表"""
        return self._gallery_controller.gallery_get_categories()

    def gallery_create_category(self, name: str, parent_id: str = None) -> dict:
        """创建分类"""
        return self._gallery_controller.gallery_create_category(name, parent_id)

    def gallery_update_category(self, category_id: str, name: str = None) -> dict:
        """重命名分类"""
        return self._gallery_controller.gallery_update_category(category_id, name)

    def gallery_move_category(self, category_id: str, parent_id: str = None) -> dict:
        """移动分类到新的父级"""
        return self._gallery_controller.gallery_move_category(category_id, parent_id)

    def gallery_delete_category(self, category_id: str, move_contents_to_parent: bool = True) -> dict:
        """删除分类（内容先上浮一级）"""
        return self._gallery_controller.gallery_delete_category(category_id, move_contents_to_parent)

    def gallery_get_thumbnail(self, asset_id: str):
        """获取资产缩略图（返回 Flask Response）"""
        return self._gallery_controller.gallery_get_thumbnail(asset_id)

    def gallery_get_asset_file(self, asset_id: str):
        """获取资产原图文件（返回 Flask Response）"""
        return self._gallery_controller.gallery_get_asset_file(asset_id)

    def gallery_get_nsfw_status(self) -> dict:
        """获取 NSFW 分级状态"""
        return self._gallery_controller.gallery_get_nsfw_status()

    def gallery_set_nsfw_enabled(self, enabled: bool) -> dict:
        """设置 NSFW 自动分级开关"""
        return self._gallery_controller.gallery_set_nsfw_enabled(enabled)

    def gallery_set_nsfw_threshold(self, threshold: float) -> dict:
        """设置 NSFW 分级阈值"""
        return self._gallery_controller.gallery_set_nsfw_threshold(threshold)

    def gallery_set_nsfw_auto_blur(self, enabled: bool) -> dict:
        """设置 NSFW 自动模糊开关"""
        return self._gallery_controller.gallery_set_nsfw_auto_blur(enabled)

    def gallery_classify_all_images(self) -> dict:
        """对所有图片进行 NSFW 分级"""
        return self._gallery_controller.gallery_classify_all_images()

    def gallery_pause_nsfw_scan(self) -> dict:
        """暂停 NSFW 扫描"""
        return self._gallery_controller.gallery_pause_nsfw_scan()

    def gallery_resume_nsfw_scan(self) -> dict:
        """恢复 NSFW 扫描"""
        return self._gallery_controller.gallery_resume_nsfw_scan()

    def gallery_cancel_nsfw_scan(self) -> dict:
        """取消 NSFW 扫描"""
        return self._gallery_controller.gallery_cancel_nsfw_scan()

    def gallery_start_background_scan(self, library_path: str = None) -> dict:
        """启动后台扫描"""
        return self._gallery_controller.gallery_start_background_scan(library_path)

    def gallery_get_scan_status(self) -> dict:
        """获取扫描状态"""
        return self._gallery_controller.gallery_get_scan_status()

    def gallery_stop_scan(self) -> dict:
        """停止扫描"""
        return self._gallery_controller.gallery_stop_scan()

    def gallery_update_preview_blurred(self, asset_id: str, blurred: bool) -> dict:
        """更新资产的模糊预览状态"""
        return self._gallery_controller.gallery_update_preview_blurred(asset_id, blurred)

    def gallery_update_asset_info(
        self,
        asset_id: str,
        filename: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[list[str]] = None,
        rating: Optional[int] = None
    ) -> dict:
        """更新资产的基本信息（文件名、备注、标签、评分）"""
        return self._gallery_controller.gallery_update_asset_info(asset_id, filename, description, tags, rating)

    def gallery_push_image_to_comfyui(self, asset_id: str) -> dict:
        """推送图片到 ComfyUI 的 LoadImage 节点"""
        return self._gallery_controller.gallery_push_image_to_comfyui(asset_id)

    def lora_pull_from_civitai(self, full: bool = False):
        """
        从 Civitai 拉取模型信息
        
        根据模型文件的哈希值从 Civitai API 获取模型信息并更新本地数据。
        
        Args:
            full: 是否全量拉取（True=重新计算所有hash，False=仅处理is_local为None的模型）
        
        Returns:
            dict: {
                "success": bool,
                "message": str,
                "updated": int
            }
        """
        from backend.src.core.lora import LoraScanner
        
        logger.info(f"[API] lora_pull_from_civitai 调用, full={full}")
        
        scanner = LoraScanner()
        stop_progress = [False]
        
        def progress_callback(stage, current, total, message, model_data=None):
            if stop_progress[0]:
                return
            if self._window:
                try:
                    import json
                    model_json = json.dumps(model_data, ensure_ascii=False) if model_data else 'null'
                    logger.debug(f"[API] 发送进度: stage={stage}, current={current}, total={total}, has_model_data={model_data is not None}")
                    js_code = f"""
                    if (window.__loraPullProgress) {{
                        window.__loraPullProgress({{
                            stage: '{stage}',
                            current: {current},
                            total: {total},
                            message: '{message.replace("'", "\\'")}',
                            modelData: {model_json}
                        }});
                    }}
                    """
                    self._window.evaluate_js(js_code)
                except Exception as e:
                    logger.warning(f"[API] 发送进度失败，停止后续更新: {str(e)}")
                    stop_progress[0] = True
        
        active = self._lora_pull_scanner
        if active is not None and active.is_pulling():
            return {
                "success": False,
                "message": "已有拉取任务在进行中"
            }
        self._lora_pull_scanner = scanner
        try:
            return scanner.pull_from_civitai(full=full, progress_callback=progress_callback)
        except Exception as e:
            logger.warning(f"[API] 拉取操作异常: {str(e)}")
            return {
                "success": False,
                "message": f"拉取操作异常: {str(e)}"
            }
        finally:
            if self._lora_pull_scanner is scanner:
                self._lora_pull_scanner = None

    def initialize_node_type_map_async(self) -> dict:
        """
        异步初始化节点类型映射表
        
        在后台线程中初始化，不阻塞主线程。
        如果缓存有效，不会重复请求远程数据。
        
        Returns:
            dict: {"success": bool, "message": str, "error": str}
        """
        try:
            import threading

            # 去重：已有后台初始化在跑就直接返回，避免快速连续调用 spawn 多个线程
            if self._node_map_init_started:
                return {"success": True, "message": "初始化已在进行中"}
            self._node_map_init_started = True

            def _init_in_background():
                try:
                    from backend.src.utils.node_mapper import node_mapper

                    if not node_mapper._plugin_info:
                        node_mapper.initialize()

                    # 如果有当前环境，扫描本地插件
                    if self._workflow_controller and self._workflow_controller._environment_manager:
                        current_env = self._workflow_controller._environment_manager.get_current_environment()
                        if current_env and current_env.path:
                            from pathlib import Path
                            custom_nodes_path = Path(current_env.path) / "custom_nodes"
                            if custom_nodes_path.exists():
                                node_mapper.scan_local_plugins(str(custom_nodes_path))
                                logger.info(f"[initialize_node_type_map_async] 扫描本地插件完成: {len(node_mapper._local_plugins)} 个")

                    logger.info("[initialize_node_type_map_async] 后台初始化完成")

                except Exception as e:
                    logger.error(f"[initialize_node_type_map_async] 后台初始化失败: {e}")
                finally:
                    # 线程结束（无论成功/失败）都复位守卫，允许下次调用重试或重新触发
                    self._node_map_init_started = False
            
            thread = threading.Thread(target=_init_in_background, daemon=True)
            thread.start()
            
            return {"success": True, "message": "初始化已在后台启动"}
            
        except Exception as e:
            logger.error(f"启动后台初始化失败: {e}")
            return {"success": False, "error": str(e)}

    def get_node_type_map(self) -> dict:
        """
        获取节点类型到插件的映射表
        
        用于前端工作流解析时识别节点所属插件。
        本方法只返回缓存数据，不扫描本地插件。
        本地插件扫描由 initialize_node_type_map_async 在后台完成。
        
        Returns:
            dict: {
                "success": bool,
                "data": {
                    "preemption_map": {node_type: plugin_id},
                    "rext_map": {node_type: [plugin_ids]},
                    "patterns": [(pattern, plugin_id)],
                    "plugin_info": {plugin_id: {name, github_url, node_count}},
                    "local_plugins": {github_url: {name, github_url, enabled}},
                    "timestamp": float,
                    "stats": {preemption_count, rext_count, pattern_count, plugin_count, local_plugin_count}
                },
                "error": str
            }
        """
        try:
            from backend.src.utils.node_mapper import node_mapper

            # 缓存为空时不在本方法里同步 initialize()（会阻塞前端等待远程数据）。
            # 改为返回当前缓存（可能是空的），并触发后台初始化；前端拿到空表也能渲染列表，
            # 节点解析在映射表就绪后自动生效。
            if not node_mapper._plugin_info:
                self.initialize_node_type_map_async()

            data = node_mapper.get_cache_data()
            return {"success": True, "data": data}

        except Exception as e:
            logger.error(f"获取节点类型映射表失败：{e}")
            return {"success": False, "error": str(e)}
