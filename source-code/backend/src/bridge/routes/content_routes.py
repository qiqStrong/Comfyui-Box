"""
内容资源路由 Mixin（bridge/routes/content_routes.py）

仅包含单行转发：`return self._content_domain.<同名方法>(...)`。
实现见 bridge/domains/content_domain.py。
"""

from typing import Optional


class ContentRoutes:
    """内容资源前端入口路由。"""

    def workflow_get_config(self):
        """获取工作流配置"""
        return self._content_domain.workflow_get_config()

    def workflow_update_config(self, updates: dict):
        """更新工作流配置"""
        return self._content_domain.workflow_update_config(updates)

    def workflow_set_env_path(self, env_id: str, path: str):
        """设置指定环境的工作流目录"""
        return self._content_domain.workflow_set_env_path(env_id, path)

    def workflow_set_global_path(self, path: str):
        """设置全局工作流目录"""
        return self._content_domain.workflow_set_global_path(path)

    def workflow_set_use_global_path(self, use_global: bool):
        """设置是否使用全局工作流目录"""
        return self._content_domain.workflow_set_use_global_path(use_global)

    def workflow_remove_env_path(self, env_id: str):
        """移除指定环境的工作流目录配置"""
        return self._content_domain.workflow_remove_env_path(env_id)

    def workflow_initialize_all_env_paths(self):
        """初始化所有环境的工作流目录配置"""
        return self._content_domain.workflow_initialize_all_env_paths()

    def lora_get_config(self):
        """获取 LoRA 完整配置"""
        return self._content_domain.lora_get_config()

    def lora_update_config(self, updates: dict):
        """更新 LoRA 配置"""
        return self._content_domain.lora_update_config(updates)

    def lora_reset_config(self):
        """重置 LoRA 配置为默认值"""
        return self._content_domain.lora_reset_config()

    def lora_get_civitai_config(self):
        """获取 Civitai 配置"""
        return self._content_domain.lora_get_civitai_config()

    def lora_update_civitai_config(self, updates: dict):
        """更新 Civitai 配置"""
        return self._content_domain.lora_update_civitai_config(updates)

    def lora_set_civitai_api_key(self, api_key: str):
        """设置 Civitai API Key"""
        return self._content_domain.lora_set_civitai_api_key(api_key)

    def lora_get_scan_paths(self):
        """获取扫描路径列表"""
        return self._content_domain.lora_get_scan_paths()

    def lora_add_scan_path(self, path: str, name: str = None, category: str = None):
        """添加扫描路径"""
        return self._content_domain.lora_add_scan_path(path, name, category)

    def lora_update_scan_path(self, path_id: str, updates: dict):
        """更新扫描路径"""
        return self._content_domain.lora_update_scan_path(path_id, updates)

    def lora_remove_scan_path(self, path_id: str):
        """删除扫描路径"""
        return self._content_domain.lora_remove_scan_path(path_id)

    def lora_get_categories(self):
        """获取分类列表"""
        return self._content_domain.lora_get_categories()

    def lora_add_category(self, name: str, id: str = None):
        """添加分类"""
        return self._content_domain.lora_add_category(name, id)

    def lora_update_category(self, category_id: str, updates: dict):
        """更新分类"""
        return self._content_domain.lora_update_category(category_id, updates)

    def lora_remove_category(self, category_id: str):
        """删除分类"""
        return self._content_domain.lora_remove_category(category_id)

    def lora_get_display_config(self):
        """获取显示配置"""
        return self._content_domain.lora_get_display_config()

    def lora_update_display_config(self, updates: dict):
        """更新显示配置"""
        return self._content_domain.lora_update_display_config(updates)

    def lora_sync_models(self):
        """同步本地 LoRA 模型（增量更新）"""
        return self._content_domain.lora_sync_models()

    def lora_pull_from_civitai(self, full: bool = False):
        """从 Civitai 拉取模型信息"""
        return self._content_domain.lora_pull_from_civitai(full)

    def lora_stop_pull(self):
        """停止从 Civitai 拉取模型信息"""
        return self._content_domain.lora_stop_pull()

    def lora_get_pull_status(self):
        """获取当前拉取状态"""
        return self._content_domain.lora_get_pull_status()

    def lora_get_models(self):
        """获取所有 LoRA 模型数据"""
        return self._content_domain.lora_get_models()

    def lora_update_model(self, model_id: str, updates: dict):
        """更新单个模型的信息"""
        return self._content_domain.lora_update_model(model_id, updates)

    def lora_batch_update_folder(self, model_ids: list, folder_id: str):
        """批量更新模型的 folder 字段"""
        return self._content_domain.lora_batch_update_folder(model_ids, folder_id)

    def lora_delete_model(self, model_id: str):
        """从列表中删除模型（不删除实际文件）"""
        return self._content_domain.lora_delete_model(model_id)

    def lora_rename_model(self, model_id: str, new_name: str):
        """重命名模型（修改文件名 + 更新 models.json）"""
        return self._content_domain.lora_rename_model(model_id, new_name)

    def lora_get_folders(self):
        """获取所有文件夹列表（用于左侧目录树）"""
        return self._content_domain.lora_get_folders()

    def lora_get_categories_with_count(self):
        """获取分类及其模型数量"""
        return self._content_domain.lora_get_categories_with_count()

    def lora_get_folder_structure(self):
        """获取文件夹结构（用于左侧导航树）"""
        return self._content_domain.lora_get_folder_structure()

    def lora_sync_folder_structure(self):
        """同步文件夹结构"""
        return self._content_domain.lora_sync_folder_structure()

    def lora_create_folder(self, scan_path_id: str, folder_name: str, parent_folder_id: str = None):
        """在指定扫描路径下创建文件夹"""
        return self._content_domain.lora_create_folder(scan_path_id, folder_name, parent_folder_id)

    def lora_update_folder(self, folder_id: str, new_name: str = None, new_parent_id: str = None):
        """更新文件夹（重命名和/或移动）"""
        return self._content_domain.lora_update_folder(folder_id, new_name, new_parent_id)

    def lora_delete_folder(self, folder_id: str):
        """删除文件夹（仅支持空文件夹）"""
        return self._content_domain.lora_delete_folder(folder_id)

    def lora_upload_preview(self, model_id: str, file_data: list, filename: str):
        """上传模型预览图/视频（支持多个，追加模式）"""
        return self._content_domain.lora_upload_preview(model_id, file_data, filename)

    def lora_get_preview_list(self, model_id: str):
        """获取模型预览图文件列表"""
        return self._content_domain.lora_get_preview_list(model_id)

    def lora_delete_preview(self, model_id: str, filename: str = None):
        """删除模型预览图"""
        return self._content_domain.lora_delete_preview(model_id, filename)

    def lora_batch_export_previews(self, model_ids: list):
        """批量导出预览图到模型文件所在目录"""
        return self._content_domain.lora_batch_export_previews(model_ids)

    def prompt_get_all(self):
        """获取所有提示词"""
        return self._content_domain.prompt_get_all()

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
        """创建新提示词"""
        return self._content_domain.prompt_create(name, positive_prompt, category_id, negative_prompt, preview_image, remark, tags, params, allow_empty_positive)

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
        """更新提示词"""
        return self._content_domain.prompt_update(prompt_id, name, positive_prompt, category_id, negative_prompt, preview_image, remark, tags, params)

    def prompt_delete(self, prompt_id: str):
        """删除提示词"""
        return self._content_domain.prompt_delete(prompt_id)

    def prompt_batch_delete(self, prompt_ids: list):
        """批量删除提示词"""
        return self._content_domain.prompt_batch_delete(prompt_ids)

    def prompt_batch_move(self, prompt_ids: list, category_id: str):
        """批量移动提示词到指定分类"""
        return self._content_domain.prompt_batch_move(prompt_ids, category_id)

    def prompt_toggle_favorite(self, prompt_id: str):
        """切换提示词收藏状态"""
        return self._content_domain.prompt_toggle_favorite(prompt_id)

    def prompt_upload_image(self, file_data: list, filename: str = None):
        """上传预览图片"""
        return self._content_domain.prompt_upload_image(file_data, filename)

    def category_get_all(self):
        """获取所有分类"""
        return self._content_domain.category_get_all()

    def category_create(self, name: str, icon: str = "folder", parent_id: str = None):
        """创建新分类"""
        return self._content_domain.category_create(name, icon, parent_id)

    def category_update(self, category_id: str, name: str = None, icon: str = None, sort_order: int = None):
        """更新分类"""
        return self._content_domain.category_update(category_id, name, icon, sort_order)

    def category_move(self, category_id: str, parent_id: str = None, index: int = 0):
        """移动分类（换父级和/或排序）"""
        return self._content_domain.category_move(category_id, parent_id, index)

    def category_delete(self, category_id: str):
        """删除分类"""
        return self._content_domain.category_delete(category_id)

    def prompt_export(self, prompt_ids: list = None):
        """导出提示词"""
        return self._content_domain.prompt_export(prompt_ids)

    def prompt_import(self, data: dict, merge: bool = True):
        """导入提示词"""
        return self._content_domain.prompt_import(data, merge)

    def get_workflows(self) -> dict:
        """获取工作流列表"""
        return self._content_domain.get_workflows()

    def get_workflow(self, filename: str) -> dict:
        """获取单个工作流详情"""
        return self._content_domain.get_workflow(filename)

    def delete_workflow(self, filename: str) -> dict:
        """删除工作流"""
        return self._content_domain.delete_workflow(filename)

    def import_workflow(self, file_content: str, filename: str = None) -> dict:
        """导入工作流"""
        return self._content_domain.import_workflow(file_content, filename)

    def export_workflow(self, filename: str) -> dict:
        """导出工作流"""
        return self._content_domain.export_workflow(filename)

    def update_workflow_info(self, filename: str, info: dict) -> dict:
        """更新工作流信息"""
        return self._content_domain.update_workflow_info(filename, info)

    def toggle_favorite(self, filename: str) -> dict:
        """切换收藏状态"""
        return self._content_domain.toggle_favorite(filename)

    def get_workflow_folders(self) -> dict:
        """获取文件夹列表"""
        return self._content_domain.get_workflow_folders()

    def create_workflow_folder(self, name: str, parent_id: str = None) -> dict:
        """创建文件夹"""
        return self._content_domain.create_workflow_folder(name, parent_id)

    def update_workflow_folder(self, folder_id: str, updates: dict) -> dict:
        """更新文件夹"""
        return self._content_domain.update_workflow_folder(folder_id, updates)

    def delete_workflow_folder(self, folder_id: str, move_contents_to_root: bool = False) -> dict:
        """删除文件夹"""
        return self._content_domain.delete_workflow_folder(folder_id, move_contents_to_root)

    def move_workflow_to_folder(self, filename: str, folder_id: str = None) -> dict:
        """移动工作流到文件夹"""
        return self._content_domain.move_workflow_to_folder(filename, folder_id)

    def batch_move_workflows_to_folder(self, filenames: list, folder_id: str = None) -> dict:
        """批量移动工作流到文件夹"""
        return self._content_domain.batch_move_workflows_to_folder(filenames, folder_id)

    def batch_toggle_workflow_favorite(self, filenames: list) -> dict:
        """批量切换工作流收藏状态"""
        return self._content_domain.batch_toggle_workflow_favorite(filenames)

    def batch_delete_workflows(self, filenames: list) -> dict:
        """批量删除工作流"""
        return self._content_domain.batch_delete_workflows(filenames)

    def check_plugins_status(self, github_urls: list) -> dict:
        """检查插件安装状态"""
        return self._content_domain.check_plugins_status(github_urls)

    def upload_workflow_preview(self, filename: str, image_data: str) -> dict:
        """上传预览图"""
        return self._content_domain.upload_workflow_preview(filename, image_data)

    def delete_workflow_preview(self, filename: str, preview_index: int) -> dict:
        """删除预览图"""
        return self._content_domain.delete_workflow_preview(filename, preview_index)

    def initialize_node_type_map_async(self) -> dict:
        """异步初始化节点类型映射表"""
        return self._content_domain.initialize_node_type_map_async()

    def get_node_type_map(self) -> dict:
        """获取节点类型到插件的映射表"""
        return self._content_domain.get_node_type_map()

    def refresh_node_type_map(self) -> dict:
        """刷新节点类型到插件的映射表"""
        return self._content_domain.refresh_node_type_map()

    def scan_local_nodes(self, force: bool = False) -> dict:
        """扫描本地节点"""
        return self._content_domain.scan_local_nodes(force)

    def get_local_node_map(self) -> dict:
        """获取本地节点映射表"""
        return self._content_domain.get_local_node_map()

    def get_local_scan_status(self) -> dict:
        """获取本地扫描状态"""
        return self._content_domain.get_local_scan_status()

    def gallery_get_assets(self) -> dict:
        """获取资产列表"""
        return self._content_domain.gallery_get_assets()

    def gallery_get_asset(self, asset_id: str) -> dict:
        """获取单个资产详情"""
        return self._content_domain.gallery_get_asset(asset_id)

    def gallery_delete_asset(self, asset_id: str) -> dict:
        """删除资产（移动到系统回收站）"""
        return self._content_domain.gallery_delete_asset(asset_id)

    def gallery_batch_delete(self, asset_ids: list[str]) -> dict:
        """批量删除资产"""
        return self._content_domain.gallery_batch_delete(asset_ids)

    def gallery_toggle_favorite(self, asset_id: str) -> dict:
        """切换收藏状态"""
        return self._content_domain.gallery_toggle_favorite(asset_id)

    def gallery_batch_favorite(self, asset_ids: list[str], favorite: bool) -> dict:
        """批量设置收藏状态"""
        return self._content_domain.gallery_batch_favorite(asset_ids, favorite)

    def gallery_get_settings(self) -> dict:
        """获取设置"""
        return self._content_domain.gallery_get_settings()

    def gallery_save_settings(self, library_path: str = None) -> dict:
        """保存设置"""
        return self._content_domain.gallery_save_settings(library_path)

    def gallery_scan(self, library_path: str = None) -> dict:
        """扫描资产库目录"""
        return self._content_domain.gallery_scan(library_path)

    def gallery_incremental_scan(self, library_path: str = None) -> dict:
        """增量扫描资产库目录"""
        return self._content_domain.gallery_incremental_scan(library_path)

    def gallery_get_workflow(self, asset_id: str) -> dict:
        """获取资产的工作流 JSON"""
        return self._content_domain.gallery_get_workflow(asset_id)

    def gallery_export_workflow(self, asset_id: str) -> dict:
        """导出工作流到工作流库"""
        return self._content_domain.gallery_export_workflow(asset_id)

    def gallery_export_workflow_to_path(self, asset_id: str, save_path: str) -> dict:
        """导出工作流到指定路径"""
        return self._content_domain.gallery_export_workflow_to_path(asset_id, save_path)

    def gallery_export_to_prompt_library(self, asset_id: str, force: bool = False) -> dict:
        """导出资产到提示词库"""
        return self._content_domain.gallery_export_to_prompt_library(asset_id, force)

    def gallery_open_location(self, asset_id: str) -> dict:
        """打开文件所在位置"""
        return self._content_domain.gallery_open_location(asset_id)

    def gallery_move_to_category(self, asset_ids: list[str], category_id: str = None) -> dict:
        """批量移动资产到分类"""
        return self._content_domain.gallery_move_to_category(asset_ids, category_id)

    def gallery_import(self, paths: list[str]) -> dict:
        """导入资产（文件/文件夹）"""
        return self._content_domain.gallery_import(paths)

    def gallery_export_zip(self, asset_ids: list[str]) -> dict:
        """导出选中资产为 ZIP"""
        return self._content_domain.gallery_export_zip(asset_ids)

    def gallery_get_categories(self) -> dict:
        """获取分类列表"""
        return self._content_domain.gallery_get_categories()

    def gallery_create_category(self, name: str, parent_id: str = None) -> dict:
        """创建分类"""
        return self._content_domain.gallery_create_category(name, parent_id)

    def gallery_update_category(self, category_id: str, name: str = None) -> dict:
        """重命名分类"""
        return self._content_domain.gallery_update_category(category_id, name)

    def gallery_move_category(self, category_id: str, parent_id: str = None) -> dict:
        """移动分类到新的父级"""
        return self._content_domain.gallery_move_category(category_id, parent_id)

    def gallery_delete_category(self, category_id: str, move_contents_to_parent: bool = True) -> dict:
        """删除分类（内容先上浮一级）"""
        return self._content_domain.gallery_delete_category(category_id, move_contents_to_parent)

    def gallery_get_thumbnail(self, asset_id: str):
        """获取资产缩略图（返回 Flask Response）"""
        return self._content_domain.gallery_get_thumbnail(asset_id)

    def gallery_get_asset_file(self, asset_id: str):
        """获取资产原图文件（返回 Flask Response）"""
        return self._content_domain.gallery_get_asset_file(asset_id)

    def gallery_get_nsfw_status(self) -> dict:
        """获取 NSFW 分级状态"""
        return self._content_domain.gallery_get_nsfw_status()

    def gallery_set_nsfw_enabled(self, enabled: bool) -> dict:
        """设置 NSFW 自动分级开关"""
        return self._content_domain.gallery_set_nsfw_enabled(enabled)

    def gallery_set_nsfw_threshold(self, threshold: float) -> dict:
        """设置 NSFW 分级阈值"""
        return self._content_domain.gallery_set_nsfw_threshold(threshold)

    def gallery_set_nsfw_auto_blur(self, enabled: bool) -> dict:
        """设置 NSFW 自动模糊开关"""
        return self._content_domain.gallery_set_nsfw_auto_blur(enabled)

    def gallery_classify_all_images(self) -> dict:
        """对所有图片进行 NSFW 分级"""
        return self._content_domain.gallery_classify_all_images()

    def gallery_pause_nsfw_scan(self) -> dict:
        """暂停 NSFW 扫描"""
        return self._content_domain.gallery_pause_nsfw_scan()

    def gallery_resume_nsfw_scan(self) -> dict:
        """恢复 NSFW 扫描"""
        return self._content_domain.gallery_resume_nsfw_scan()

    def gallery_cancel_nsfw_scan(self) -> dict:
        """取消 NSFW 扫描"""
        return self._content_domain.gallery_cancel_nsfw_scan()

    def gallery_start_background_scan(self, library_path: str = None) -> dict:
        """启动后台扫描"""
        return self._content_domain.gallery_start_background_scan(library_path)

    def gallery_get_scan_status(self) -> dict:
        """获取扫描状态"""
        return self._content_domain.gallery_get_scan_status()

    def gallery_stop_scan(self) -> dict:
        """停止扫描"""
        return self._content_domain.gallery_stop_scan()

    def gallery_update_preview_blurred(self, asset_id: str, blurred: bool) -> dict:
        """更新资产的模糊预览状态"""
        return self._content_domain.gallery_update_preview_blurred(asset_id, blurred)

    def gallery_update_asset_info(
        self,
        asset_id: str,
        filename: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[list[str]] = None,
        rating: Optional[int] = None
    ) -> dict:
        """更新资产的基本信息（文件名、备注、标签、评分）"""
        return self._content_domain.gallery_update_asset_info(asset_id, filename, description, tags, rating)

    def gallery_push_image_to_comfyui(self, asset_id: str) -> dict:
        """推送图片到 ComfyUI 的 LoadImage 节点"""
        return self._content_domain.gallery_push_image_to_comfyui(asset_id)
