"""
窗口与桌面外壳路由 Mixin（bridge/routes/window_routes.py）

仅包含单行转发：`return self._window_domain.<同名方法>(...)`。
实现见 bridge/domains/window_domain.py。
"""


class WindowRoutes:
    """窗口与桌面外壳前端入口路由。"""

    def ping(self):
        """前端心跳信号，用于健康检查"""
        return self._window_domain.ping()

    def getAppInfo(self):
        """获取应用信息"""
        return self._window_domain.getAppInfo()

    def getCloseBehavior(self) -> dict:
        """获取关闭行为设置"""
        return self._window_domain.getCloseBehavior()

    def setCloseBehavior(self, action: str, dontAskAgain: bool) -> dict:
        """保存关闭行为设置"""
        return self._window_domain.setCloseBehavior(action, dontAskAgain)

    def set_exit_request_handler(self, handler):
        """注册退出收尾函数（main.py 的 _request_exit，内部使用）"""
        return self._window_domain.set_exit_request_handler(handler)

    def set_close_dialog_handlers(self, on_cancel=None, on_shown=None):
        """注册关闭确认框回调（取消 / 已显示）"""
        return self._window_domain.set_close_dialog_handlers(on_cancel, on_shown)

    def notifyCloseDialogShown(self):
        """前端确认框已渲染（后端超时兜底据此判断 JS 是否无响应）"""
        return self._window_domain.notifyCloseDialogShown()

    def cancelClose(self):
        """用户取消关闭（点取消 / 关闭确认框）"""
        return self._window_domain.cancelClose()

    def closeApp(self):
        """关闭当前实例（只关自己：本窗口、本进程、自己的托盘与 ComfyUI）"""
        return self._window_domain.closeApp()

    def minimizeApp(self):
        """最小化应用"""
        return self._window_domain.minimizeApp()

    def minimizeToTray(self):
        """最小化到系统托盘（隐藏窗口），不退出"""
        return self._window_domain.minimizeToTray()

    def restoreFromTray(self):
        """从托盘恢复窗口"""
        return self._window_domain.restoreFromTray()

    def maximizeApp(self):
        """最大化/还原应用窗口（保留系统托盘栏）"""
        return self._window_domain.maximizeApp()

    def isMaximized(self):
        """检查窗口是否最大化"""
        return self._window_domain.isMaximized()

    def set_dpi_scale(self, dpi_scale: float):
        """设置 DPI 缩放因子（由 main.py 在启动时调用）"""
        return self._window_domain.set_dpi_scale(dpi_scale)

    def resetWindowPosition(self):
        """重置窗口位置到当前显示器中心，并恢复默认尺寸"""
        return self._window_domain.resetWindowPosition()

    def checkWindowBounds(self):
        """检查并修复窗口边界"""
        return self._window_domain.checkWindowBounds()

    def beginWindowDrag(self):
        """开始系统原生窗口拖动（前端标题栏 mousedown 触发）。"""
        return self._window_domain.beginWindowDrag()

    def beginWindowResize(self, corner: str):
        """开始系统原生窗口缩放（前端四角手柄 mousedown 触发）。"""
        return self._window_domain.beginWindowResize(corner)

    def forceReleaseMouse(self):
        """强制释放鼠标（供前端 ESC 键调用）"""
        return self._window_domain.forceReleaseMouse()

    def restoreWindowOnDrag(self, mouse_x=None, mouse_y=None):
        """在最大化状态下拖动时还原窗口（供前端 mousedown 事件调用）"""
        return self._window_domain.restoreWindowOnDrag(mouse_x, mouse_y)

    def toggleFullscreen(self):
        """切换全屏模式"""
        return self._window_domain.toggleFullscreen()

    def fullscreenToMaximize(self):
        """从全屏直接切换到最大化状态"""
        return self._window_domain.fullscreenToMaximize()

    def isFullscreen(self):
        """检查是否全屏"""
        return self._window_domain.isFullscreen()

    def moveWindow(self, x, y):
        """移动窗口，使窗口中心位于指定位置"""
        return self._window_domain.moveWindow(x, y)

    def moveWindowTo(self, x, y):
        """移动窗口到指定位置（窗口左上角）"""
        return self._window_domain.moveWindowTo(x, y)

    def resizeWindow(self, width, height):
        """改变窗口大小并居中显示"""
        return self._window_domain.resizeWindow(width, height)

    def resizeWindowWithPosition(self, width, height, x, y):
        """改变窗口大小并移动到指定位置（用于拖动调整窗口大小）"""
        return self._window_domain.resizeWindowWithPosition(width, height, x, y)

    def open_url(self, url: str):
        """在浏览器中打开 URL（根据用户设置的浏览器）"""
        return self._window_domain.open_url(url)

    def open_html_preview(self, html: str) -> dict:
        """把内嵌预览 HTML 写成临时文件并在系统浏览器打开"""
        return self._window_domain.open_html_preview(html)

    def get_installed_browsers(self):
        """获取系统已安装的浏览器列表"""
        return self._window_domain.get_installed_browsers()

    def get_app_version(self):
        """获取应用版本号"""
        return self._window_domain.get_app_version()

    def get_local_release_info(self):
        """读取随应用分发的 version.json，作为离线可用的更新日志来源。"""
        return self._window_domain.get_local_release_info()

    def select_directory(self):
        """Open directory selection dialog."""
        return self._window_domain.select_directory()

    def select_file(self, file_types=()):
        """Open file selection dialog."""
        return self._window_domain.select_file(file_types)

    def save_file_dialog(self, default_name: str = "", file_filter: str = "JSON files (*.json)"):
        """Open file save dialog."""
        return self._window_domain.save_file_dialog(default_name, file_filter)

    def save_preset_to_file(self, file_path: str, preset_data: dict):
        """Save preset data to file."""
        return self._window_domain.save_preset_to_file(file_path, preset_data)

    def batch_export_presets(self, presets_data: list, save_path: str):
        """批量导出预设到文件"""
        return self._window_domain.batch_export_presets(presets_data, save_path)

    def save_image_with_dialog(self, image_url: str, suggested_filename: str = None) -> dict:
        """显示文件保存对话框并下载图片"""
        return self._window_domain.save_image_with_dialog(image_url, suggested_filename)

    def inject_script_to_comfyui_iframe(self, script_content: str) -> dict:
        """注入脚本到 ComfyUI iframe"""
        return self._window_domain.inject_script_to_comfyui_iframe(script_content)

    def get_system_monitor_data(self):
        """获取系统监控数据"""
        return self._window_domain.get_system_monitor_data()

    def get_monitor_data(self):
        """获取监控中心数据（新格式）"""
        return self._window_domain.get_monitor_data()

    def toggle_floating_window(self, visible: bool):
        """切换悬浮窗显示状态"""
        return self._window_domain.toggle_floating_window(visible)

    def close_floating_window(self):
        """关闭悬浮窗"""
        return self._window_domain.close_floating_window()

    def resize_floating_window(self, width: int, height: int) -> dict:
        """调整悬浮窗尺寸"""
        return self._window_domain.resize_floating_window(width, height)

    def floating_window_ready(self, width: int = None, height: int = None) -> dict:
        """悬浮窗前端渲染完成回调"""
        return self._window_domain.floating_window_ready(width, height)

    def get_floating_window_position(self):
        """获取悬浮窗位置"""
        return self._window_domain.get_floating_window_position()

    def save_floating_window_position(self, x: int, y: int):
        """保存悬浮窗位置"""
        return self._window_domain.save_floating_window_position(x, y)

    def get_floating_window_visible(self):
        """获取悬浮窗可见状态"""
        return self._window_domain.get_floating_window_visible()

    def get_floating_window_settings(self):
        """获取悬浮窗设置"""
        return self._window_domain.get_floating_window_settings()

    def update_floating_window_settings(self, settings: dict):
        """更新悬浮窗设置"""
        return self._window_domain.update_floating_window_settings(settings)

    def get_hardware_info(self):
        """获取硬件信息"""
        return self._window_domain.get_hardware_info()

    def get_network_interface_name(self):
        """获取活动网络接口名称"""
        return self._window_domain.get_network_interface_name()

    def get_hardware_monitor_status(self):
        """获取硬件监控状态"""
        return self._window_domain.get_hardware_monitor_status()

    def get_folder_shortcuts(self):
        """获取文件夹快捷方式配置"""
        return self._window_domain.get_folder_shortcuts()

    def save_folder_shortcuts(self, shortcuts):
        """保存文件夹快捷方式配置"""
        return self._window_domain.save_folder_shortcuts(shortcuts)

    def open_folder(self, path):
        """在文件管理器中打开文件夹"""
        return self._window_domain.open_folder(path)

    def validate_folder_path(self, path):
        """验证文件夹路径是否有效"""
        return self._window_domain.validate_folder_path(path)

    def browse_folder_for_shortcut(self):
        """打开系统文件夹选择器（用于文件夹快捷方式）"""
        return self._window_domain.browse_folder_for_shortcut()

    def open_log_file(self, log_file_path: str):
        """打开日志文件"""
        return self._window_domain.open_log_file(log_file_path)
