"""
API 类（桥接层唯一入口：组合根 + 路由）

前端可调用的 API 类（注意：类名必须是 Api）。

注意: pywebview 序列化机制
- 公共属性和方法会被暴露给前端 JavaScript（含从路由 Mixin 继承的方法）
- 以单下划线 _ 开头的属性被视为私有，不会被序列化
- 所有内部对象引用（window、控制器、领域对象等）必须使用私有命名

分层约定（详见 AGENTS.md 4.8 与 docs/architecture/api-domains.md）：
- 本文件只负责创建控制器/领域对象、注入依赖与极少量生命周期接线；
- 前端入口方法按领域拆在 bridge/routes/*_routes.py，全部为单行路由；
- 业务实现位于 bridge/domains/*_domain.py。
"""

from backend.src.bridge.routes.ai_routes import AIRoutes
from backend.src.bridge.routes.content_routes import ContentRoutes
from backend.src.bridge.routes.environment_routes import EnvironmentRoutes
from backend.src.bridge.routes.plugin_routes import PluginRoutes
from backend.src.bridge.routes.system_routes import SystemRoutes
from backend.src.bridge.routes.tela_routes import TelaRoutes
from backend.src.bridge.routes.window_routes import WindowRoutes
from backend.src.utils.logger import app_logger as logger


class Api(WindowRoutes, EnvironmentRoutes, ContentRoutes, SystemRoutes, AIRoutes, PluginRoutes, TelaRoutes):
    """
    前端可调用的 API 类（注意：类名必须是 Api）
    """

    def __init__(self):
        """初始化 API 类：创建控制器与领域对象并完成依赖注入"""
        self._window = None

        # 直接初始化所有控制器 - 使用私有属性命名
        from backend.src.core.config import ModuleConfigManager
        from backend.src.bridge.controllers.environment_controller import EnvironmentController
        from backend.src.bridge.controllers.system_monitor_controller import SystemMonitorController
        from backend.src.core.system_proxy_manager import SystemProxyManager
        from backend.src.core.settings_manager import SettingsManager

        self._module_config_manager = ModuleConfigManager()
        self._environment_controller = EnvironmentController()
        self._system_monitor_controller = SystemMonitorController()
        self._system_proxy_manager = SystemProxyManager()
        self._settings_manager = SettingsManager()

        # 依赖 environment_controller 的控制器稍后初始化
        from backend.src.bridge.controllers.folder_shortcut_controller import FolderShortcutController
        from backend.src.bridge.controllers.version_controller import VersionController
        from backend.src.bridge.controllers.plugin_controller_bridge import PluginControllerBridge
        from backend.src.bridge.controllers.marketplace_controller_bridge import MarketplaceControllerBridge
        from backend.src.bridge.controllers.ai_controller import AIController

        self._folder_shortcut_controller = FolderShortcutController(self._environment_controller.manager)
        self._version_controller = VersionController(environment_manager=self._environment_controller.manager)
        self._plugin_controller = PluginControllerBridge(environment_manager=self._environment_controller.manager)
        self._marketplace_controller = MarketplaceControllerBridge(
            environment_manager=self._environment_controller.manager,
            settings_manager=self._settings_manager
        )
        self._ai_controller = AIController()

        # 依赖管理控制器
        from backend.src.bridge.controllers.dependency_controller import DependencyController
        self._dependency_controller = DependencyController(environment_manager=self._environment_controller.manager)

        # 救援模式控制器
        from backend.src.bridge.controllers.rescue_controller import RescueController
        self._rescue_controller = RescueController(environment_manager=self._environment_controller.manager)

        # 自动更新控制器
        from backend.src.core.updater import UpdateController
        self._update_controller = UpdateController(settings_manager=self._settings_manager)

        # LoRA 配置管理器
        from backend.src.core.config import LoraConfigManager
        self._lora_config_manager = LoraConfigManager()

        # 工作流配置管理器
        from backend.src.core.config import WorkflowConfigManager
        self._workflow_config_manager = WorkflowConfigManager()

        # 提示词库控制器
        from backend.src.bridge.controllers.prompt_library_controller import PromptLibraryController
        self._prompt_library_controller = PromptLibraryController()

        # 工作流管理控制器
        from backend.src.bridge.controllers.workflow_controller import WorkflowController
        self._workflow_controller = WorkflowController(
            environment_manager=self._environment_controller.manager,
            plugin_controller=self._plugin_controller,
            workflow_config_manager=self._workflow_config_manager
        )

        # 资产库控制器
        from backend.src.gallery.controller import gallery_controller
        self._gallery_controller = gallery_controller

        # 缓存管理服务
        from backend.src.core.cache import CacheService
        self._cache_service = CacheService()

        # 领域子 API（Api 仅做路由；实现见 bridge/domains/）
        from backend.src.bridge.domains.ai_domain import AIDomain
        from backend.src.bridge.domains.content_domain import ContentDomain
        from backend.src.bridge.domains.environment_domain import EnvironmentDomain
        from backend.src.bridge.domains.plugin_domain import PluginMarketDomain
        from backend.src.bridge.domains.system_domain import SystemDomain
        from backend.src.bridge.domains.tela_domain import TelaDomain
        from backend.src.bridge.domains.window_domain import WindowDomain

        self._ai_domain = AIDomain(ai_controller=self._ai_controller)
        self._plugin_domain = PluginMarketDomain(
            plugin_controller=self._plugin_controller,
            marketplace_controller=self._marketplace_controller,
        )
        self._content_domain = ContentDomain(
            environment_controller=self._environment_controller,
            workflow_config_manager=self._workflow_config_manager,
            lora_config_manager=self._lora_config_manager,
            workflow_controller=self._workflow_controller,
            prompt_library_controller=self._prompt_library_controller,
            gallery_controller=self._gallery_controller,
        )
        self._environment_domain = EnvironmentDomain(
            dependency_controller=self._dependency_controller,
            environment_controller=self._environment_controller,
            rescue_controller=self._rescue_controller,
            version_controller=self._version_controller,
            workflow_config_manager=self._workflow_config_manager,
            workflow_controller=self._workflow_controller,
            settings_manager=self._settings_manager,
        )
        self._window_domain = WindowDomain(
            environment_controller=self._environment_controller,
            folder_shortcut_controller=self._folder_shortcut_controller,
            settings_manager=self._settings_manager,
            system_monitor_controller=self._system_monitor_controller,
            comfyui_process_provider=lambda: self._environment_domain.comfyui_process,
        )
        self._system_domain = SystemDomain(
            cache_service=self._cache_service,
            module_config_manager=self._module_config_manager,
            settings_manager=self._settings_manager,
            system_proxy_manager=self._system_proxy_manager,
            update_controller=self._update_controller,
            window_domain=self._window_domain,
            environment_controller=self._environment_controller,
            gallery_controller=self._gallery_controller,
            prompt_library_controller=self._prompt_library_controller,
            workflow_controller=self._workflow_controller,
        )

        self._tela_domain = TelaDomain(
            settings_manager=self._settings_manager,
            environment_controller=self._environment_controller,
        )

        # 开发环境断言：验证关键属性是私有的
        if __debug__:
            assert hasattr(self, '_window'), "window 引用必须是私有属性"
            assert hasattr(self, '_environment_controller'), "environment_controller 必须是私有属性"
            assert hasattr(self, '_module_config_manager'), "module_config_manager 必须是私有属性"
            for domain_attr in (
                '_ai_domain', '_plugin_domain', '_content_domain',
                '_system_domain', '_environment_domain', '_window_domain', '_tela_domain',
            ):
                assert hasattr(self, domain_attr), f"{domain_attr} 必须是私有属性"

        logger.debug("[API] __init__ 完成（直接初始化模式）")
        logger.debug("[API] 所有内部引用已设置为私有属性")
        # 调试：打印所有公共方法
        public_methods = [name for name in dir(self) if not name.startswith('_') and callable(getattr(self, name))]
        logger.debug(f"[API] 公共方法数量: {len(public_methods)}")
        logger.debug(f"[API] 前 20 个公共方法: {public_methods[:20]}")

    def set_window(self, window):
        """设置窗口引用（内部使用）"""
        logger.debug("[API] set_window 被调用")
        self._window = window

        # 将窗口引用传递给所有控制器
        self._environment_controller.set_window(window)
        self._folder_shortcut_controller.set_window(window)
        self._version_controller.set_window(window)
        self._plugin_controller.set_window(window)
        self._marketplace_controller.set_window(window)
        self._ai_controller.window = window
        self._dependency_controller.set_window(window)
        self._rescue_controller.set_window(window)
        self._update_controller.set_window(window)

        # 需要窗口引用的领域对象
        self._content_domain._set_window(window)
        self._environment_domain._set_window(window)
        self._system_domain._set_window(window)
        self._window_domain._set_window(window)

        # 初始化工作流控制器
        self._workflow_controller.initialize()

    def _get_window_hwnd(self) -> int:
        """取主窗口句柄（兼容入口，实现见 WindowDomain）。"""
        return self._window_domain._get_window_hwnd()

    @property
    def _comfyui_process(self):
        """兼容旧访问方式：返回已创建的 ComfyUI 进程对象（未创建为 None）。"""
        return self._environment_domain.comfyui_process

    @property
    def _frontend_heartbeat_received(self) -> bool:
        """兼容 main.py 健康检查读取。"""
        return self._window_domain._frontend_heartbeat_received

    @property
    def _restart_requested(self) -> bool:
        """兼容 main.py 重启标记读取。"""
        return self._system_domain._restart_requested
