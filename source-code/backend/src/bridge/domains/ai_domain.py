"""
AI 助手领域 API（bridge/domains/ai_domain.py）

层级：Api（唯一入口容器）→ 领域模块 → 能力组（不再往下分目录）
单一维度：按业务能力归属划分。本域只承载 AI 对话助手能力。

能力组：
- 话题与会话：ai_create_topic / ai_get_topics / ai_delete_topic / ai_rename_topic / ai_get_messages / ai_clear_messages / ai_export_chat
- 消息生成：ai_send_message_with_config / ai_stop_generation / ai_process_file / ai_test_connection
- 模型配置：ai_list_configs / ai_get_config_detail / ai_create_config / ai_update_config / ai_delete_config / ai_set_default_config / ai_test_config / ai_get_default_config / ai_get_available_models / ai_set_topic_config / ai_get_topic_config
- 系统提示词：ai_get_system_prompts / ai_create_system_prompt / ai_update_system_prompt / ai_delete_system_prompt / ai_set_active_system_prompt / ai_get_active_system_prompt / ai_set_default_system_prompt
- 搜索配置：ai_get_search_config / ai_update_search_config / ai_test_search_connection
"""


class AIDomain:
    def __init__(self, ai_controller):
        self._ai_controller = ai_controller

    def ai_create_topic(self, name: str = "新对话"):
        """
        创建新话题
        
        Args:
            name: 话题名称，默认为"新对话"
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_create_topic(name)

    def ai_get_topics(self):
        """
        获取所有话题
        
        Returns:
            dict: 话题列表
        """
        return self._ai_controller.ai_get_topics()

    def ai_delete_topic(self, topic_id: str):
        """
        删除话题
        
        Args:
            topic_id: 话题 ID
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_delete_topic(topic_id)

    def ai_rename_topic(self, topic_id: str, name: str):
        """
        重命名话题
        
        Args:
            topic_id: 话题 ID
            name: 新名称
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_rename_topic(topic_id, name)

    def ai_send_message_with_config(self, topic_id: str, content: str, config_id: str, deep_thinking: bool = False, web_search_enabled: bool = False, system_prompt: str = None, files: list = None):
        """
        使用指定配置发送消息并开始流式响应
        
        Args:
            topic_id: 话题 ID
            content: 用户消息内容
            config_id: API 配置 ID
            deep_thinking: 是否启用深度思考（默认 False）
            web_search_enabled: 是否启用联网搜索（默认 False）
            system_prompt: 系统提示词（可选）
            files: 文件列表（可选）
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_send_message_with_config(topic_id, content, config_id, deep_thinking, web_search_enabled, system_prompt, files)

    def ai_get_messages(self, topic_id: str, limit: int = 100, offset: int = 0):
        """
        获取话题的消息列表
        
        Args:
            topic_id: 话题 ID
            limit: 返回的最大消息数
            offset: 偏移量（用于分页）
            
        Returns:
            dict: 消息列表
        """
        return self._ai_controller.ai_get_messages(topic_id, limit, offset)

    def ai_clear_messages(self, topic_id: str):
        """
        清空话题的所有消息
        
        Args:
            topic_id: 话题 ID
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_clear_messages(topic_id)

    def ai_test_connection(self, provider: str, config: dict):
        """
        测试服务商连接
        
        Args:
            provider: 服务商名称
            config: 服务商配置
            
        Returns:
            dict: 测试结果
        """
        return self._ai_controller.ai_test_connection(provider, config)

    def ai_get_search_config(self):
        """
        获取搜索配置
        
        Returns:
            dict: 搜索配置
        """
        return self._ai_controller.ai_get_search_config()

    def ai_update_search_config(self, config: dict):
        """
        更新搜索配置
        
        Args:
            config: 搜索配置
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_update_search_config(config)

    def ai_test_search_connection(self, provider: str, config: dict):
        """
        测试搜索引擎连接
        
        Args:
            provider: 搜索引擎名称（duckduckgo/google）
            config: 搜索引擎配置
            
        Returns:
            dict: 测试结果
        """
        return self._ai_controller.ai_test_search_connection(provider, config)

    def ai_stop_generation(self, topic_id: str):
        """
        停止当前话题的 AI 生成
        
        Args:
            topic_id: 话题 ID
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_stop_generation(topic_id)

    def ai_list_configs(self):
        """
        获取所有 API 配置列表
        
        Returns:
            dict: 配置列表
        """
        return self._ai_controller.ai_list_configs()

    def ai_get_config_detail(self, config_id: str):
        """
        获取配置详情
        
        Args:
            config_id: 配置 ID
            
        Returns:
            dict: 配置详情
        """
        return self._ai_controller.ai_get_config_detail(config_id)

    def ai_create_config(self, config: dict):
        """
        创建新配置
        
        Args:
            config: 配置数据
            
        Returns:
            dict: 操作结果（包含新配置 ID）
        """
        return self._ai_controller.ai_create_config(config)

    def ai_update_config(self, config_id: str, config: dict):
        """
        更新配置
        
        Args:
            config_id: 配置 ID
            config: 配置数据
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_update_config(config_id, config)

    def ai_delete_config(self, config_id: str):
        """
        删除配置
        
        Args:
            config_id: 配置 ID
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_delete_config(config_id)

    def ai_set_default_config(self, config_id: str):
        """
        设置默认配置
        
        Args:
            config_id: 配置 ID
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_set_default_config(config_id)

    def ai_test_config(self, config_id: str):
        """
        测试配置连接
        
        Args:
            config_id: 配置 ID
            
        Returns:
            dict: 测试结果
        """
        return self._ai_controller.ai_test_config(config_id)

    def ai_get_available_models(self, provider: str, config: dict):
        """
        获取服务商的可用模型列表
        
        Args:
            provider: 服务商名称
            config: 服务商配置
            
        Returns:
            dict: 模型列表
        """
        return self._ai_controller.ai_get_available_models(provider, config)

    def ai_get_default_config(self):
        """
        获取默认配置 ID
        
        Returns:
            dict: 默认配置 ID
        """
        return self._ai_controller.ai_get_default_config()

    def ai_set_topic_config(self, topic_id: str, config_id: str):
        """
        设置对话的激活配置
        
        Args:
            topic_id: 对话 ID
            config_id: API 配置 ID
            
        Returns:
            dict: 操作结果
        """
        return self._ai_controller.ai_set_topic_config(topic_id, config_id)

    def ai_get_topic_config(self, topic_id: str):
        """
        获取对话的激活配置
        
        Args:
            topic_id: 对话 ID
            
        Returns:
            dict: 配置 ID
        """
        return self._ai_controller.ai_get_topic_config(topic_id)

    def ai_export_chat(self, topic_id: str, format: str = "json"):
        """
        导出聊天记录
        
        Args:
            topic_id: 话题 ID
            format: 导出格式，支持 "json" 或 "markdown"
            
        Returns:
            dict: 导出结果
        """
        return self._ai_controller.ai_export_chat(topic_id, format)

    def ai_get_system_prompts(self):
        """
        获取所有系统提示词预设
        
        Returns:
            dict: {
                "success": bool,
                "presets": List[dict],
                "error_message": str
            }
        """
        return self._ai_controller.ai_get_system_prompts()

    def ai_create_system_prompt(self, name: str, content: str):
        """
        创建新的系统提示词预设
        
        Args:
            name: 预设名称
            content: 提示词内容
            
        Returns:
            dict: {
                "success": bool,
                "preset": dict,
                "error_message": str
            }
        """
        return self._ai_controller.ai_create_system_prompt(name, content)

    def ai_update_system_prompt(self, preset_id: str, name: str = None, content: str = None):
        """
        更新现有系统提示词预设
        
        Args:
            preset_id: 预设ID
            name: 新名称（可选）
            content: 新内容（可选）
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str
            }
        """
        return self._ai_controller.ai_update_system_prompt(preset_id, name, content)

    def ai_delete_system_prompt(self, preset_id: str):
        """
        删除系统提示词预设
        
        Args:
            preset_id: 预设ID
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str
            }
        """
        return self._ai_controller.ai_delete_system_prompt(preset_id)

    def ai_set_active_system_prompt(self, topic_id: str, preset_id: str = None):
        """
        设置对话的激活系统提示词预设
        
        Args:
            topic_id: 对话ID
            preset_id: 预设ID（None表示"无"）
            
        Returns:
            dict: {
                "success": bool,
                "error_message": str
            }
        """
        return self._ai_controller.ai_set_active_system_prompt(topic_id, preset_id)

    def ai_get_active_system_prompt(self, topic_id: str):
        """
        获取对话的激活系统提示词预设
        
        Args:
            topic_id: 对话ID
            
        Returns:
            dict: {
                "success": bool,
                "preset_id": str | None,
                "has_record": bool,
                "default_preset_id": str | None,
                "error_message": str
            }
        """
        return self._ai_controller.ai_get_active_system_prompt(topic_id)

    def ai_set_default_system_prompt(self, preset_id: str):
        """
        设置全局默认系统提示词预设
        
        Args:
            preset_id: 预设ID
            
        Returns:
            dict: {
                "success": bool,
                "default_preset_id": str | None,
                "error_message": str
            }
        """
        return self._ai_controller.ai_set_default_system_prompt(preset_id)

    def ai_process_file(self, file_data: str, file_name: str, file_type: str, file_size: int):
        """
        处理上传的文件
        
        Args:
            file_data: Base64编码的文件数据
            file_name: 文件名
            file_type: MIME类型
            file_size: 文件大小（字节）
            
        Returns:
            dict: {
                "success": bool,
                "file_id": str,
                "processed_data": dict,
                "error_message": str
            }
        """
        return self._ai_controller.ai_process_file(file_data, file_name, file_type, file_size)
