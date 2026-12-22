"""
AI 助手路由 Mixin（bridge/routes/ai_routes.py）

仅包含单行转发：`return self._ai_domain.<同名方法>(...)`。
实现见 bridge/domains/ai_domain.py。
"""


class AIRoutes:
    """AI 助手前端入口路由。"""

    def ai_create_topic(self, name: str = "新对话"):
        """创建新话题"""
        return self._ai_domain.ai_create_topic(name)

    def ai_get_topics(self):
        """获取所有话题"""
        return self._ai_domain.ai_get_topics()

    def ai_delete_topic(self, topic_id: str):
        """删除话题"""
        return self._ai_domain.ai_delete_topic(topic_id)

    def ai_rename_topic(self, topic_id: str, name: str):
        """重命名话题"""
        return self._ai_domain.ai_rename_topic(topic_id, name)

    def ai_send_message_with_config(self, topic_id: str, content: str, config_id: str, deep_thinking: bool = False, web_search_enabled: bool = False, system_prompt: str = None, files: list = None):
        """使用指定配置发送消息并开始流式响应"""
        return self._ai_domain.ai_send_message_with_config(topic_id, content, config_id, deep_thinking, web_search_enabled, system_prompt, files)

    def ai_get_messages(self, topic_id: str, limit: int = 100, offset: int = 0):
        """获取话题的消息列表"""
        return self._ai_domain.ai_get_messages(topic_id, limit, offset)

    def ai_clear_messages(self, topic_id: str):
        """清空话题的所有消息"""
        return self._ai_domain.ai_clear_messages(topic_id)

    def ai_test_connection(self, provider: str, config: dict):
        """测试服务商连接"""
        return self._ai_domain.ai_test_connection(provider, config)

    def ai_get_search_config(self):
        """获取搜索配置"""
        return self._ai_domain.ai_get_search_config()

    def ai_update_search_config(self, config: dict):
        """更新搜索配置"""
        return self._ai_domain.ai_update_search_config(config)

    def ai_test_search_connection(self, provider: str, config: dict):
        """测试搜索引擎连接"""
        return self._ai_domain.ai_test_search_connection(provider, config)

    def ai_stop_generation(self, topic_id: str):
        """停止当前话题的 AI 生成"""
        return self._ai_domain.ai_stop_generation(topic_id)

    def ai_list_configs(self):
        """获取所有 API 配置列表"""
        return self._ai_domain.ai_list_configs()

    def ai_get_config_detail(self, config_id: str):
        """获取配置详情"""
        return self._ai_domain.ai_get_config_detail(config_id)

    def ai_create_config(self, config: dict):
        """创建新配置"""
        return self._ai_domain.ai_create_config(config)

    def ai_update_config(self, config_id: str, config: dict):
        """更新配置"""
        return self._ai_domain.ai_update_config(config_id, config)

    def ai_delete_config(self, config_id: str):
        """删除配置"""
        return self._ai_domain.ai_delete_config(config_id)

    def ai_set_default_config(self, config_id: str):
        """设置默认配置"""
        return self._ai_domain.ai_set_default_config(config_id)

    def ai_test_config(self, config_id: str):
        """测试配置连接"""
        return self._ai_domain.ai_test_config(config_id)

    def ai_get_available_models(self, provider: str, config: dict):
        """获取服务商的可用模型列表"""
        return self._ai_domain.ai_get_available_models(provider, config)

    def ai_get_default_config(self):
        """获取默认配置 ID"""
        return self._ai_domain.ai_get_default_config()

    def ai_set_topic_config(self, topic_id: str, config_id: str):
        """设置对话的激活配置"""
        return self._ai_domain.ai_set_topic_config(topic_id, config_id)

    def ai_get_topic_config(self, topic_id: str):
        """获取对话的激活配置"""
        return self._ai_domain.ai_get_topic_config(topic_id)

    def ai_export_chat(self, topic_id: str, format: str = "json"):
        """导出聊天记录"""
        return self._ai_domain.ai_export_chat(topic_id, format)

    def ai_get_system_prompts(self):
        """获取所有系统提示词预设"""
        return self._ai_domain.ai_get_system_prompts()

    def ai_create_system_prompt(self, name: str, content: str):
        """创建新的系统提示词预设"""
        return self._ai_domain.ai_create_system_prompt(name, content)

    def ai_update_system_prompt(self, preset_id: str, name: str = None, content: str = None):
        """更新现有系统提示词预设"""
        return self._ai_domain.ai_update_system_prompt(preset_id, name, content)

    def ai_delete_system_prompt(self, preset_id: str):
        """删除系统提示词预设"""
        return self._ai_domain.ai_delete_system_prompt(preset_id)

    def ai_set_active_system_prompt(self, topic_id: str, preset_id: str = None):
        """设置对话的激活系统提示词预设"""
        return self._ai_domain.ai_set_active_system_prompt(topic_id, preset_id)

    def ai_get_active_system_prompt(self, topic_id: str):
        """获取对话的激活系统提示词预设"""
        return self._ai_domain.ai_get_active_system_prompt(topic_id)

    def ai_set_default_system_prompt(self, preset_id: str):
        """设置全局默认系统提示词预设"""
        return self._ai_domain.ai_set_default_system_prompt(preset_id)

    def ai_process_file(self, file_data: str, file_name: str, file_type: str, file_size: int):
        """处理上传的文件"""
        return self._ai_domain.ai_process_file(file_data, file_name, file_type, file_size)
