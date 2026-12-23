"""
窗口与桌面外壳领域 API（bridge/domains/window_domain.py）

层级：Api（入口容器）→ routes 路由 Mixin → 领域模块 → 能力组
单一维度：按业务能力归属划分。本域承载：
- 窗口控制：拖动 / 缩放 / 最大化 / 全屏 / DPI / 位置 / 窗口边界
- 托盘与关闭：最小化到托盘、关闭确认回调、退出兜底
- 桌面工具：文件/目录对话框、图片另存、iframe 脚本注入、浏览器检测与链接打开
- 监控与快捷方式：监控悬浮窗、硬件信息、文件夹快捷方式
- 应用信息：版本、发布信息、前端心跳
"""

import json
import sys
import threading
import time
import uuid
from pathlib import Path
from tkinter import filedialog
from backend.src.core.settings_manager import SettingsManager
from backend.src.utils import image_downloader
from backend.src.utils.logger import app_logger as logger


class WindowDomain:
    def __init__(
        self,
        *,
        environment_controller,
        folder_shortcut_controller,
        settings_manager,
        system_monitor_controller,
        comfyui_process_provider=None,
    ):
        self._environment_controller = environment_controller
        self._folder_shortcut_controller = folder_shortcut_controller
        self._settings_manager = settings_manager
        self._system_monitor_controller = system_monitor_controller
        self._comfyui_process_provider = comfyui_process_provider or (lambda: None)
        self._window = None
        self._is_maximized = False
        self._is_fullscreen = False
        self._window_state = None
        self._stop_listener = False
        self._dpi_scale = 1.0
        self._frontend_heartbeat_received = False
        self._exit_request_handler = None
        self._close_dialog_cancel_handler = None
        self._close_dialog_shown_handler = None

    def _set_window(self, window):
        """注入主窗口引用。"""
        self._window = window

    def _on_window_size_setting_changed(self):
        """设置中的窗口尺寸变化后，清理缓存的最大化状态。"""
        self._window_state = None
        if self._is_maximized:
            self._is_maximized = False

    def ping(self):
        """前端心跳信号，用于健康检查"""
        self._frontend_heartbeat_received = True
        return {"status": "ok"}

    def getAppInfo(self):
        """获取应用信息"""
        import sys
        import backend
        return {
            "version": backend.get_version(),
            "env": f"host_python_{sys.version_info.major}.{sys.version_info.minor}"
        }

    def getCloseBehavior(self) -> dict:
        """获取关闭行为设置"""
        try:
            result = self._settings_manager.get_settings()
            if result.get("success"):
                settings = result.get("settings", {})
                behavior = settings.get("closeBehavior", {})
                return {
                    "success": True,
                    "action": behavior.get("action"),
                    "dontAskAgain": behavior.get("dontAskAgain", False)
                }
            return {"success": False, "action": None, "dontAskAgain": False}
        except Exception as e:
            logger.error(f"[getCloseBehavior] 获取关闭行为设置失败: {str(e)}")
            return {"success": False, "action": None, "dontAskAgain": False}

    def setCloseBehavior(self, action: str, dontAskAgain: bool) -> dict:
        """保存关闭行为设置"""
        try:
            result = self._settings_manager.update_settings({
                "closeBehavior": {
                    "action": action,
                    "dontAskAgain": dontAskAgain
                }
            })
            return {
                "success": result.get("success", False),
                "message": result.get("message", "")
            }
        except Exception as e:
            logger.error(f"[setCloseBehavior] 保存关闭行为设置失败: {str(e)}")
            return {"success": False, "message": str(e)}

    def set_exit_request_handler(self, handler):
        """注册退出收尾函数（main.py 的 _request_exit，内部使用）"""
        self._exit_request_handler = handler

    def set_close_dialog_handlers(self, on_cancel=None, on_shown=None):
        """注册关闭确认框回调（取消 / 已显示）"""
        self._close_dialog_cancel_handler = on_cancel
        self._close_dialog_shown_handler = on_shown

    def notifyCloseDialogShown(self):
        """前端确认框已渲染（后端超时兜底据此判断 JS 是否无响应）"""
        try:
            if self._close_dialog_shown_handler:
                self._close_dialog_shown_handler()
            return {"success": True}
        except Exception as e:
            logger.warning(f"[notifyCloseDialogShown] 回调失败: {e}")
            return {"success": False, "message": str(e)}

    def cancelClose(self):
        """用户取消关闭（点取消 / 关闭确认框）"""
        try:
            if self._close_dialog_cancel_handler:
                self._close_dialog_cancel_handler()
            logger.info("[cancelClose] 已取消关闭，窗口保留")
            return {"success": True}
        except Exception as e:
            logger.warning(f"[cancelClose] 取消失败: {e}")
            return {"success": False, "message": str(e)}

    def closeApp(self):
        """关闭当前实例（只关自己：本窗口、本进程、自己的托盘与 ComfyUI）"""
        logger.info("[closeApp] 开始执行")
        try:
            if self._exit_request_handler:
                # 收敛到 main.py 的 _shutdown_once（销毁悬浮窗/托盘/监控/ComfyUI/HTTP）
                self._exit_request_handler("closeApp")
            else:
                self._close_app_fallback()
            logger.info("[closeApp] 执行完毕")
            return {"success": True}
        except Exception as e:
            logger.error(f"[closeApp] 执行失败: {e}")
            return {"success": False, "message": str(e)}

    def minimizeApp(self):
        """最小化应用"""
        if self._window:
            # 如果窗口处于最大化状态，先还原再最小化
            # 这样可以避免最小化后恢复时出现状态混乱
            if self._is_maximized:
                logger.debug("[最小化] 窗口处于最大化状态，先还原")
                try:
                    import ctypes
                    user32 = ctypes.windll.user32
                    
                    hwnd = self._get_window_hwnd()

                    if hwnd:
                        # 先还原窗口
                        if self._window_state:
                            x = self._window_state['x']
                            y = self._window_state['y']
                            width = self._window_state['width']
                            height = self._window_state['height']
                            
                            # SWP_NOZORDER = 0x0004
                            user32.SetWindowPos(hwnd, None, x, y, width, height, 0x0004)
                            logger.debug(f"[最小化] 已还原窗口: ({x}, {y}), {width}x{height}")
                        
                        self._is_maximized = False
                except Exception as e:
                    logger.error(f"[最小化] 还原窗口失败: {e}")
            
            # 执行最小化
            self._window.minimize()
            logger.debug("[最小化] 窗口已最小化")

    def minimizeToTray(self):
        """最小化到系统托盘（隐藏窗口），不退出"""
        try:
            if self._close_dialog_cancel_handler:
                self._close_dialog_cancel_handler()
            from backend.src.ui import system_tray_manager
            
            if not system_tray_manager.is_running:
                system_tray_manager.show()
                logger.info("[minimizeToTray] 托盘图标已创建")
            
            if self._window:
                self._window.hide()
                logger.info("[minimizeToTray] 窗口已隐藏到托盘")
            
            return {"success": True}
        except Exception as e:
            logger.error(f"[minimizeToTray] 最小化到托盘失败: {e}")
            return {"success": False, "message": str(e)}

    def restoreFromTray(self):
        """从托盘恢复窗口"""
        try:
            if self._window:
                self._window.show()
                logger.info("[restoreFromTray] 窗口已从托盘恢复")
            
            return {"success": True}
        except Exception as e:
            logger.error(f"[restoreFromTray] 恢复窗口失败: {e}")
            return {"success": False, "message": str(e)}

    def maximizeApp(self):
            """最大化/还原应用窗口（保留系统托盘栏）"""
            if not self._window:
                logger.error("[最大化] 错误: 窗口对象不存在")
                return

            try:
                import ctypes

                hwnd = self._get_window_hwnd()

                if hwnd:
                    user32 = ctypes.windll.user32

                    if self._is_maximized:
                        logger.debug("[最大化] 还原窗口")
                        width, height = self._get_settings_window_size()
                        logger.debug(f"[最大化] 从设置获取窗口大小: {width}x{height}")
                        
                        if self._window_state:
                            x = self._window_state['x']
                            y = self._window_state['y']
                        else:
                            x = 100
                            y = 100

                        user32.SetWindowPos(hwnd, None, x, y, width, height, 0x0004)
                        logger.debug(f"[最大化] 还原到: ({x}, {y}), 大小: {width}x{height}")

                        self._is_maximized = False
                    else:
                        # 保存当前窗口位置和大小
                        self._save_window_rect(hwnd)

                        # 获取窗口当前所在的显示器信息
                        from backend.src.utils.window_bounds import get_monitor_info
                        
                        monitor_info = get_monitor_info(hwnd)
                        if not monitor_info:
                            logger.warning("[最大化] 无法获取显示器信息，使用降级方案")
                            self._maximize_fallback()
                            return

                        # 使用工作区（排除任务栏）
                        work_rect = monitor_info['work_rect']
                        work_left, work_top, work_right, work_bottom = work_rect
                        work_width = work_right - work_left
                        work_height = work_bottom - work_top

                        logger.debug(f"[最大化] 当前显示器工作区大小: {work_width}x{work_height}")
                        logger.debug(f"[最大化] 当前显示器工作区位置: ({work_left}, {work_top})")

                        # 移动并调整窗口大小到当前显示器的工作区
                        # SWP_NOZORDER = 0x0004
                        user32.SetWindowPos(
                            hwnd, 
                            None, 
                            work_left, 
                            work_top, 
                            work_width, 
                            work_height, 
                            0x0004
                        )

                        logger.debug("[最大化] 窗口已最大化到当前显示器的工作区")
                        self._is_maximized = True
                else:
                    # 降级方案：使用 pywebview API
                    logger.debug("[最大化] 窗口句柄获取失败，使用降级方案")
                    self._maximize_fallback()

            except Exception as e:
                logger.error(f"[最大化] 异常: {e}")
                import traceback
                traceback.print_exc()
                # 降级方案
                self._maximize_fallback()

    def isMaximized(self):
        """检查窗口是否最大化"""
        return self._is_maximized

    def set_dpi_scale(self, dpi_scale: float):
        """设置 DPI 缩放因子（由 main.py 在启动时调用）"""
        self._dpi_scale = dpi_scale
        logger.debug(f"[DPI] 缩放因子已设置: {dpi_scale}")

    def resetWindowPosition(self):
        """
        重置窗口位置到当前显示器中心，并恢复默认尺寸
        
        用于多显示器环境下窗口移出可视区域时的恢复。
        同时重置窗口大小，解决窗口尺寸大于目标屏幕的问题。
        
        注意：此 API 由前端在适当时机调用（如用户点击按钮），
        在主 UI 线程中执行，符合 Windows 线程亲和性要求。
        
        Returns:
            dict: {"success": bool, "message": str}
        """
        try:
            from backend.src.utils.window_bounds import reset_window_to_center

            hwnd = self._get_window_hwnd()

            if hwnd:
                # 从配置获取默认窗口尺寸
                default_width, default_height = self._get_settings_window_size()
                
                # 重置窗口到当前显示器中心，并恢复默认尺寸
                success = reset_window_to_center(hwnd, default_width, default_height)
                
                if success:
                    logger.info(f"[resetWindowPosition] 窗口已重置: 位置居中, 尺寸{default_width}x{default_height}")
                    return {"success": True, "message": "窗口位置已重置"}
                else:
                    logger.warning("[resetWindowPosition] 窗口位置重置失败")
                    return {"success": False, "message": "窗口位置重置失败"}
            else:
                logger.error("[resetWindowPosition] 无法找到窗口")
                return {"success": False, "message": "无法找到窗口"}
                
        except Exception as e:
            logger.error(f"[resetWindowPosition] 异常: {e}", exc_info=True)
            return {"success": False, "message": f"重置窗口位置时出错: {str(e)}"}

    def checkWindowBounds(self):
        """
        检查并修复窗口边界
        
        用于前端在窗口获得焦点等时机调用，确保窗口在可视区域内。
        
        Returns:
            dict: {"success": bool, "adjusted": bool, "message": str}
        """
        try:
            from backend.src.utils.window_bounds import check_and_fix_window_bounds

            hwnd = self._get_window_hwnd()

            if hwnd:
                adjusted = check_and_fix_window_bounds(hwnd)
                
                if adjusted:
                    logger.info("[checkWindowBounds] 窗口边界已修复")
                    return {"success": True, "adjusted": True, "message": "窗口边界已修复"}
                else:
                    return {"success": True, "adjusted": False, "message": "窗口边界正常"}
            else:
                return {"success": False, "adjusted": False, "message": "无法找到窗口"}
                
        except Exception as e:
            logger.error(f"[checkWindowBounds] 异常: {e}", exc_info=True)
            return {"success": False, "adjusted": False, "message": f"检查窗口边界时出错: {str(e)}"}

    def beginWindowDrag(self):
        """开始系统原生窗口拖动（前端标题栏 mousedown 触发）。

        不走 pywebview 的 .pywebview-drag-region：那套实现每个 mousemove 都要
        经 WebView2 WebMessage 回调 Python 再 SetWindowPos，拖动卡顿，松开鼠标
        后积压的消息还会让窗口继续漂移。这里改发 WM_NCLBUTTONDOWN(HTCAPTION)，
        由 Windows 接管拖动循环，全程不再经过 JS 桥。
        """
        if not self._window:
            return {"success": False, "message": "窗口对象不存在"}

        if self._is_fullscreen:
            return {"success": False, "message": "全屏状态下不支持拖动"}

        try:
            from backend.src.utils.window_bounds import (
                HTCAPTION,
                enter_native_window_loop,
                is_window_zoomed,
                restore_window_for_drag,
            )

            hwnd = self._get_window_hwnd()
            if not hwnd:
                return {"success": False, "message": "无法获取窗口句柄"}

            if self._is_maximized or is_window_zoomed(hwnd):
                width, height = self._get_settings_window_size()
                restored = restore_window_for_drag(hwnd, width, height)
                if restored is None:
                    return {"success": False, "message": "无法还原最大化窗口"}
                self._is_maximized = False
                self._window_state = None
                logger.debug(f"[窗口拖动] 最大化窗口已还原: {restored}")

            enter_native_window_loop(
                hwnd, HTCAPTION, ui_dispatch=self._native_window_ui_dispatch()
            )
            return {"success": True}
        except Exception as e:
            logger.error(f"[窗口拖动] 启动原生拖动失败: {e}", exc_info=True)
            return {"success": False, "message": str(e)}

    def beginWindowResize(self, corner: str):
        """开始系统原生窗口缩放（前端四角手柄 mousedown 触发）。

        缩放结束后由 _persist_window_size_after_resize 把窗口尺寸写回设置，
        前端不再逐帧调用桥接接口。
        """
        if not self._window:
            return {"success": False, "message": "窗口对象不存在"}

        try:
            from backend.src.utils.window_bounds import (
                WINDOW_RESIZE_HIT_TESTS,
                enter_native_window_loop,
                is_window_zoomed,
            )

            hit_test = WINDOW_RESIZE_HIT_TESTS.get(corner)
            if hit_test is None:
                return {"success": False, "message": f"未知的缩放手柄: {corner}"}

            hwnd = self._get_window_hwnd()
            if not hwnd:
                return {"success": False, "message": "无法获取窗口句柄"}

            if self._is_maximized or is_window_zoomed(hwnd):
                return {"success": False, "message": "最大化状态下不支持缩放"}

            enter_native_window_loop(
                hwnd,
                hit_test,
                on_finished=lambda: self._persist_window_size_after_resize(hwnd),
                ui_dispatch=self._native_window_ui_dispatch(),
            )
            return {"success": True}
        except Exception as e:
            logger.error(f"[窗口缩放] 启动原生缩放失败: {e}", exc_info=True)
            return {"success": False, "message": str(e)}

    def forceReleaseMouse(self):
        """强制释放鼠标（供前端 ESC 键调用）"""
        try:
            import ctypes
            
            user32 = ctypes.windll.user32
            
            # 获取窗口句柄
            hwnd = self._get_window_hwnd()
            
            if hwnd:
                # 释放鼠标捕获
                user32.ReleaseCapture()
                
                # 发送取消消息
                WM_CANCELMODE = 0x001F
                WM_LBUTTONUP = 0x0202
                user32.PostMessageW(hwnd, WM_CANCELMODE, 0, 0)
                user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, 0)
                
                # 枚举子窗口并发送释放消息
                def enum_child_windows_callback(child_hwnd, lparam):
                    user32.PostMessageW(child_hwnd, WM_CANCELMODE, 0, 0)
                    user32.PostMessageW(child_hwnd, WM_LBUTTONUP, 0, 0)
                    return True
                
                EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                user32.EnumChildWindows(hwnd, EnumWindowsProc(enum_child_windows_callback), 0)
                
                logger.debug("[强制释放] 鼠标已释放")
                return {"success": True}
            
            return {"success": False, "error": "无法获取窗口句柄"}
            
        except Exception as e:
            logger.error(f"[强制释放] 失败: {e}")
            return {"success": False, "error": str(e)}

    def restoreWindowOnDrag(self, mouse_x=None, mouse_y=None):
        """
        在最大化状态下拖动时还原窗口（供前端 mousedown 事件调用）
        
        前端在最大化时使用 pywebview-no-drag 禁用原生拖动，
        由本方法完成还原并启动原生拖动操作。
        
        Args:
            mouse_x: 鼠标点击位置的 X 坐标（相对于视口）
            mouse_y: 鼠标点击位置的 Y 坐标（相对于视口）
        
        Returns:
            dict: 包含 success 和 message 的字典
        """
        if not self._window:
            logger.warning("[拖动还原] 窗口对象不存在")
            return {"success": False, "message": "窗口对象不存在"}
        
        if not self._is_maximized:
            logger.debug("[拖动还原] 窗口未最大化，无需还原")
            return {"success": False, "message": "窗口未最大化"}
        
        try:
            import ctypes
            
            user32 = ctypes.windll.user32
            
            hwnd = self._get_window_hwnd()
            
            if not hwnd:
                logger.error("[拖动还原] 无法获取窗口句柄")
                return {"success": False, "message": "无法获取窗口句柄"}
            
            from backend.src.utils.window_bounds import POINT, MONITORINFO
            
            width, height = self._get_settings_window_size()
            logger.debug(f"[拖动还原] 从设置获取窗口大小: {width}x{height}")
            
            cursor_pos = POINT()
            user32.GetCursorPos(ctypes.pointer(cursor_pos))
            screen_mouse_x = cursor_pos.x
            screen_mouse_y = cursor_pos.y
            
            x = round(screen_mouse_x - width / 2)
            y = round(screen_mouse_y - height / 2)
            logger.debug(f"[拖动还原] 以鼠标屏幕位置 ({screen_mouse_x}, {screen_mouse_y}) 为中心计算窗口位置: ({x}, {y})")
            
            hmonitor = user32.MonitorFromPoint(cursor_pos, 2)
            monitor_info = MONITORINFO()
            monitor_info.cbSize = ctypes.sizeof(MONITORINFO)
            user32.GetMonitorInfoW(hmonitor, ctypes.pointer(monitor_info))
            work_area = monitor_info.rcWork
            
            if x < work_area.left:
                x = work_area.left
            elif x + width > work_area.right:
                x = work_area.right - width
            
            if y < work_area.top:
                y = work_area.top
            elif y + height > work_area.bottom:
                y = work_area.bottom - height
            
            GWL_STYLE = -16
            WS_MAXIMIZE = 0x01000000
            SWP_FRAMECHANGED = 0x0020
            SWP_NOZORDER = 0x0004
            SWP_NOACTIVATE = 0x0010
            
            style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            if style & WS_MAXIMIZE:
                style &= ~WS_MAXIMIZE
                user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
                logger.debug("[拖动还原] 已移除 WS_MAXIMIZE 样式")
            
            user32.SetWindowPos(hwnd, None, x, y, width, height, SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOACTIVATE)
            logger.debug(f"[拖动还原] 还原到: ({x}, {y}), 大小: {width}x{height}")
            
            self._is_maximized = False
            self._window_state = None
            
            return {
                "success": True, 
                "message": "窗口已还原",
                "windowX": round(x / self._dpi_scale),
                "windowY": round(y / self._dpi_scale)
            }
            
        except Exception as e:
            logger.error(f"[拖动还原] 异常: {e}")
            return {"success": False, "message": str(e)}

    def toggleFullscreen(self):
        """切换全屏模式"""
        if self._window:
            self._window.toggle_fullscreen()
            # 切换全屏状态
            self._is_fullscreen = not self._is_fullscreen
            logger.debug(f"[API] 全屏状态切换为: {self._is_fullscreen}")

    def fullscreenToMaximize(self):
        """
        从全屏直接切换到最大化状态
        跳过中间的恢复窗口步骤，避免闪烁
        """
        if not self._window:
            return {"success": False, "message": "窗口对象不存在"}
        
        if not self._is_fullscreen:
            return {"success": False, "message": "当前不是全屏状态"}
        
        try:
            import ctypes
            user32 = ctypes.windll.user32
            
            hwnd = self._get_window_hwnd()
            
            if hwnd:
                self._save_window_rect(hwnd)
                
                from backend.src.utils.window_bounds import MONITORINFO
                
                hmonitor = user32.MonitorFromWindow(hwnd, 2)
                
                monitor_info = MONITORINFO()
                monitor_info.cbSize = ctypes.sizeof(MONITORINFO)
                user32.GetMonitorInfoW(hmonitor, ctypes.pointer(monitor_info))
                
                work_area = monitor_info.rcWork
                work_width = work_area.right - work_area.left
                work_height = work_area.bottom - work_area.top
                
                self._window.toggle_fullscreen()
                self._is_fullscreen = False
                
                user32.SetWindowPos(hwnd, None, work_area.left, work_area.top, 
                                   work_width, work_height, 0x0004)
                
                self._is_maximized = True
                logger.debug(f"[全屏转最大化] 完成，窗口大小: {work_width}x{work_height}")
                return {"success": True}
            
            return {"success": False, "message": "无法获取窗口句柄"}
            
        except Exception as e:
            logger.error(f"[全屏转最大化] 异常: {e}")
            return {"success": False, "message": str(e)}

    def isFullscreen(self):
        """检查是否全屏"""
        return self._is_fullscreen

    def moveWindow(self, x, y):
        """移动窗口，使窗口中心位于指定位置
        
        前端传入逻辑像素（CSS像素），需转换为物理像素后调用 Win32 API。
        """
        if not self._window:
            return
        
        physical_x = round(x * self._dpi_scale)
        physical_y = round(y * self._dpi_scale)
        
        try:
            import ctypes
            user32 = ctypes.windll.user32
            
            hwnd = self._get_window_hwnd()

            if hwnd:
                from backend.src.utils.window_bounds import RECT
                
                rect = RECT()
                user32.GetWindowRect(hwnd, ctypes.pointer(rect))
                width = rect.right - rect.left
                height = rect.bottom - rect.top
                
                new_x = round(physical_x - width / 2)
                new_y = round(physical_y - height / 2)
                
                user32.SetWindowPos(hwnd, None, new_x, new_y, 0, 0, 0x0001 | 0x0004)
        except Exception:
            self._window.move(x, y)

    def moveWindowTo(self, x, y):
        """移动窗口到指定位置（窗口左上角）
        
        前端传入逻辑像素（CSS像素），需转换为物理像素后调用 Win32 API。
        """
        if not self._window:
            return
        
        physical_x = round(x * self._dpi_scale)
        physical_y = round(y * self._dpi_scale)
        
        try:
            import ctypes
            user32 = ctypes.windll.user32
            
            hwnd = self._get_window_hwnd()
            
            if hwnd:
                user32.SetWindowPos(hwnd, None, physical_x, physical_y, 0, 0, 0x0001 | 0x0004)
        except Exception:
            self._window.move(x, y)

    def resizeWindow(self, width, height):
        """改变窗口大小并居中显示
        
        前端传入逻辑像素（CSS像素），内部需转换为物理像素进行边界检查，
        再转换回逻辑像素调用 pywebview API。
        
        Args:
            width: 窗口宽度（逻辑像素）
            height: 窗口高度（逻辑像素）
        """
        if not self._window:
            return False
        
        try:
            import ctypes
            
            user32 = ctypes.windll.user32
            
            screen_width = user32.GetSystemMetrics(0)
            screen_height = user32.GetSystemMetrics(1)
            
            physical_width = round(width * self._dpi_scale)
            physical_height = round(height * self._dpi_scale)
            
            max_width = round(screen_width * 0.95)
            max_height = round(screen_height * 0.95)
            
            adjusted_physical_width = min(physical_width, max_width)
            adjusted_physical_height = min(physical_height, max_height)
            
            x = max(0, (screen_width - adjusted_physical_width) // 2)
            y = max(0, (screen_height - adjusted_physical_height) // 2)
            
            logical_width = round(adjusted_physical_width / self._dpi_scale)
            logical_height = round(adjusted_physical_height / self._dpi_scale)
            logical_x = round(x / self._dpi_scale)
            logical_y = round(y / self._dpi_scale)
            
            logger.debug(f"[resizeWindow] 屏幕尺寸: {screen_width}x{screen_height}")
            logger.debug(f"[resizeWindow] 请求窗口大小: {width}x{height} (逻辑)")
            logger.debug(f"[resizeWindow] 调整后窗口大小: {logical_width}x{logical_height} (逻辑)")
            logger.debug(f"[resizeWindow] 窗口位置: ({logical_x}, {logical_y}) (逻辑)")
            
            self._window.resize(logical_width, logical_height)
            self._window.move(logical_x, logical_y)
            
            return True
        except Exception as e:
            logger.error(f"[resizeWindow] 调整窗口大小失败: {e}")
            try:
                self._window.resize(width, height)
                return True
            except (OSError, RuntimeError) as resize_error:
                logger.error(f"[resizeWindow] 降级方案也失败: {resize_error}")
                return False

    def resizeWindowWithPosition(self, width, height, x, y):
        """改变窗口大小并移动到指定位置（用于拖动调整窗口大小）
        
        前端传入逻辑像素（CSS像素），内部需转换为物理像素进行边界检查，
        再转换回逻辑像素调用 pywebview API。
        
        Args:
            width: 窗口宽度（逻辑像素）
            height: 窗口高度（逻辑像素）
            x: 窗口 X 坐标（逻辑像素）
            y: 窗口 Y 坐标（逻辑像素）
            
        Returns:
            bool: 操作是否成功
        """
        if not self._window:
            return False
        
        try:
            import ctypes
            
            user32 = ctypes.windll.user32
            
            virtual_x = user32.GetSystemMetrics(76)
            virtual_y = user32.GetSystemMetrics(77)
            virtual_width = user32.GetSystemMetrics(78)
            virtual_height = user32.GetSystemMetrics(79)
            
            physical_width = round(width * self._dpi_scale)
            physical_height = round(height * self._dpi_scale)
            physical_x = round(x * self._dpi_scale)
            physical_y = round(y * self._dpi_scale)
            
            min_physical_width = round(1280 * self._dpi_scale)
            min_physical_height = round(720 * self._dpi_scale)
            
            adjusted_physical_width = max(min_physical_width, min(physical_width, round(virtual_width * 0.95)))
            adjusted_physical_height = max(min_physical_height, min(physical_height, round(virtual_height * 0.95)))
            
            adjusted_physical_x = max(virtual_x, min(physical_x, virtual_x + virtual_width - adjusted_physical_width))
            adjusted_physical_y = max(virtual_y, min(physical_y, virtual_y + virtual_height - adjusted_physical_height))
            
            logical_width = round(adjusted_physical_width / self._dpi_scale)
            logical_height = round(adjusted_physical_height / self._dpi_scale)
            logical_x = round(adjusted_physical_x / self._dpi_scale)
            logical_y = round(adjusted_physical_y / self._dpi_scale)
            
            self._window.resize(logical_width, logical_height)
            self._window.move(logical_x, logical_y)
            
            return True
        except Exception as e:
            logger.error(f"[resizeWindowWithPosition] 调整窗口大小和位置失败: {e}")
            try:
                self._window.resize(width, height)
                self._window.move(x, y)
                return True
            except (OSError, RuntimeError) as fallback_error:
                logger.error(f"[resizeWindowWithPosition] 降级方案也失败: {fallback_error}")
                return False

    def open_url(self, url: str):
        """
        在浏览器中打开 URL（根据用户设置的浏览器）
        
        Args:
            url: 要打开的 URL 地址
            
        Returns:
            dict: 操作结果
        """
        try:
            from backend.src.utils.browser_detector import open_url_with_browser
            
            # 获取用户设置的浏览器
            browser_path = None
            try:
                from backend.src.core.settings_manager import SettingsManager
                settings = SettingsManager()
                config = settings.load_config()
                browser_path = config.get("general", {}).get("selectedBrowser", "")
                if not browser_path:
                    browser_path = None
            except Exception:
                pass
            
            success = open_url_with_browser(url, browser_path)
            
            if success:
                return {
                    "success": True,
                    "message": f"已在浏览器中打开: {url}"
                }
            else:
                return {
                    "success": False,
                    "error": "打开 URL 失败"
                }
        except Exception as e:
            return {
                "success": False,
                "error": f"打开 URL 失败: {str(e)}"
            }

    # 预览 HTML 体积上限（与前端 WorkspaceFrame 的 MAX_PREVIEW_HTML_LENGTH 一致）
    MAX_HTML_PREVIEW_BYTES = 32 * 1024 * 1024

    def open_html_preview(self, html: str) -> dict:
        """
        把内嵌预览 HTML 写成临时文件并在系统浏览器中打开。

        工作台是跨源 iframe，window.open() 无参会被宿主当作新窗口交给外部浏览器
        打开 about:blank，写入的页面内容会丢失。Bridge 插件把收集到的 HTML 转交
        主窗口后走这里：落盘到用户数据 data/temp/html_preview，再按用户设置的浏览器打开。

        Args:
            html: 完整 HTML 文本（如节点「在新标签页打开图片」写入的 img 页面）

        Returns:
            dict: 与 open_url 一致的成功/失败结构
        """
        try:
            if not isinstance(html, str) or not html.strip():
                return {"success": False, "error": "预览内容为空"}
            data = html.encode("utf-8")
            if len(data) > self.MAX_HTML_PREVIEW_BYTES:
                return {"success": False, "error": "预览内容过大"}

            from backend.src.utils.paths import get_data_dir

            preview_dir = get_data_dir("temp") / "html_preview"
            preview_dir.mkdir(parents=True, exist_ok=True)
            target = preview_dir / f"preview_{uuid.uuid4().hex}.html"
            target.write_bytes(data)
            return self.open_url(target.resolve().as_uri())
        except Exception as e:
            logger.error(f"[open_html_preview] 打开 HTML 预览失败: {e}")
            return {"success": False, "error": f"打开 HTML 预览失败: {str(e)}"}

    def get_installed_browsers(self):
        """
        获取系统已安装的浏览器列表
        
        Returns:
            dict: 包含浏览器列表的响应
        """
        try:
            from backend.src.utils.browser_detector import get_installed_browsers
            browsers = get_installed_browsers()
            return {
                "success": True,
                "browsers": browsers
            }
        except Exception as e:
            return {
                "success": False,
                "error": f"获取浏览器列表失败: {str(e)}",
                "browsers": []
            }

    def get_app_version(self):
        """
        获取应用版本号
        
        Returns:
            str: 版本号
        """
        import sys
        from pathlib import Path
        
        logger.info(f"[get_app_version] sys.frozen: {getattr(sys, 'frozen', False)}")
        logger.info(f"[get_app_version] sys._MEIPASS: {getattr(sys, '_MEIPASS', 'N/A')}")
        
        try:
            import backend
            logger.info(f"[get_app_version] backend module: {backend}")
            logger.info(f"[get_app_version] backend.__file__: {getattr(backend, '__file__', 'N/A')}")
            version = backend.get_version()
            logger.info(f"[get_app_version] version from backend.get_version(): {version}")
            return version
        except Exception as e:
            logger.error(f"[get_app_version] 导入 backend 失败: {e}")
            
            if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
                version_file = Path(sys._MEIPASS) / "comfyui_box_version.py"
                logger.info(f"[get_app_version] 尝试直接读取: {version_file}")
                logger.info(f"[get_app_version] 文件存在: {version_file.exists()}")
                if version_file.exists():
                    content = version_file.read_text(encoding='utf-8')
                    logger.info(f"[get_app_version] 文件内容: {content}")
                    for line in content.splitlines():
                        if line.startswith('__version__'):
                            version = line.split('=')[1].strip().strip('"').strip("'")
                            logger.info(f"[get_app_version] 解析版本: {version}")
                            return version
            return "1.0.0"

    def get_local_release_info(self):
        """
        读取随应用分发的 version.json，作为离线可用的更新日志来源。

        GitHub API 在部分网络环境下不可达，或 fork 尚无 Release 时，
        前端用它兜底展示当前构建的更新说明。

        Returns:
            dict: {
                "success": bool,
                "version": str,
                "published_at": str,
                "release_notes": str,
                "file_size": int,
                "error": str (失败时)
            }
        """
        import json
        from backend.src.utils.paths import get_project_root, get_internal_dir

        project_root = get_project_root()
        candidates = [
            project_root / "version.json",
            # 开发环境 project_root 是 source-code/，真正的发布元数据在仓库根目录；
            # 打包环境这里是 exe 同级目录的上一级，通常不存在，不会误读。
            project_root.parent / "version.json",
            get_internal_dir() / "version.json",
        ]

        best = None
        for path in candidates:
            try:
                if not path.is_file():
                    continue
                data = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(data, dict):
                    continue
                # 取发布时间最新的一份：开发环境里 source-code/version.json 往往是旧数据
                published = str(data.get("published_at", ""))
                if best is None or published > best[0]:
                    best = (published, data, path)
            except Exception as e:
                logger.warning(f"[get_local_release_info] 读取 {path} 失败: {e}")

        if best is not None:
            _, data, path = best
            logger.dev(f"[get_local_release_info] 使用 {path}")
            return {
                "success": True,
                "version": str(data.get("version", "")),
                "published_at": str(data.get("published_at", "")),
                "release_notes": str(data.get("release_notes", "")),
                "file_size": int(data.get("file_size") or 0),
            }

        logger.warning("[get_local_release_info] 未找到可用的本地 version.json")
        return {"success": False, "error": "本地 version.json 不存在"}

    def select_directory(self):
        """
        Open directory selection dialog.
        
        Returns:
            dict: Selected directory path
        """
        return self._environment_controller.select_directory()

    def select_file(self, file_types=()):
        """
        Open file selection dialog.
        
        Args:
            file_types: Tuple of file type filters
        
        Returns:
            dict: Selected file path
        """
        return self._environment_controller.select_file(file_types)

    def save_file_dialog(self, default_name: str = "", file_filter: str = "JSON files (*.json)"):
        """
        Open file save dialog.
        
        Args:
            default_name: Default file name
            file_filter: File filter
            
        Returns:
            dict: Save file path
        """
        return self._environment_controller.save_file_dialog(default_name, file_filter)

    def save_preset_to_file(self, file_path: str, preset_data: dict):
        """
        Save preset data to file.
        
        Args:
            file_path: File save path
            preset_data: Preset data
            
        Returns:
            dict: Operation result
        """
        return self._environment_controller.save_preset_to_file(file_path, preset_data)

    def batch_export_presets(self, presets_data: list, save_path: str):
        """
        批量导出预设到文件
        
        Args:
            presets_data: 预设数据列表
            save_path: 保存路径
        """
        return self._environment_controller.batch_export_presets(presets_data, save_path)

    def save_image_with_dialog(self, image_url: str, suggested_filename: str = None) -> dict:
        """
        显示文件保存对话框并下载图片
        
        该方法是图片下载功能的核心入口，负责协调整个下载流程：
        1. 验证图片 URL 的有效性
        2. 从配置中读取上次的下载路径
        3. 显示系统原生的文件保存对话框
        4. 下载图片到用户选择的位置
        5. 保存下载路径以便下次使用
        
        工作流程：
        - 参数验证 → 读取配置 → 显示对话框 → 下载图片 → 保存配置 → 返回结果
        
        错误处理：
        - USER_CANCELLED: 用户取消操作（静默处理）
        - INVALID_URL: 图片 URL 无效或无法访问
        - DOWNLOAD_FAILED: 网络下载失败
        - PERMISSION_DENIED: 文件系统权限不足
        - DISK_FULL: 磁盘空间不足
        - TKINTER_UNAVAILABLE: 文件对话框不可用
        - UNKNOWN_ERROR: 其他未知错误

        Args:
            image_url: 图片完整 URL（支持 http/https/data 协议）
            suggested_filename: 建议的文件名（可选，如果不提供则自动生成）

        Returns:
            dict: {
                "success": bool,           # 操作是否成功
                "message": str,            # 成功或错误信息
                "saved_path": str,         # 保存的完整路径（仅成功时）
                "error_code": str          # 错误代码（仅失败时）
            }
        """
        import os
        import traceback
        from datetime import datetime

        try:
            logger.info("[图片下载] ===== 开始图片保存流程 =====")
            
            # ========== 步骤 1: 验证 image_url 参数 ==========
            # 确保 URL 不为空且格式正确
            if not image_url:
                logger.error("[图片下载] 参数验证失败: image_url 为空")
                return {
                    "success": False,
                    "message": "图片 URL 不能为空",
                    "error_code": "INVALID_URL"
                }

            # 使用 image_downloader 模块验证 URL 格式和协议
            if not image_downloader.validate_image_url(image_url):
                logger.error("[图片下载] URL 验证失败")
                return {
                    "success": False,
                    "message": "无法访问图片",
                    "error_code": "INVALID_URL"
                }

            logger.debug(f"[图片下载] URL 验证通过: {image_url[:100]}{'...' if len(image_url) > 100 else ''}")

            # ========== 步骤 2: 读取初始下载目录 ==========
            # 优先从 WebView2 Preferences 读取（与浏览器行为一致）
            # 如果读取失败，则从 SettingsManager 读取
            from backend.src.utils.webview2_preferences import WebView2PreferencesManager
            
            settings_manager = SettingsManager()
            webview2_prefs = WebView2PreferencesManager()
            
            # 始终读取应用配置，作为 WebView2 Preferences 不可用时的稳定回退。
            settings_initial_dir = settings_manager.get_last_download_path()

            # 尝试从 WebView2 Preferences 读取
            initial_dir = webview2_prefs.get_last_download_directory()
            
            # 如果 WebView2 Preferences 中没有，则从 SettingsManager 读取
            if not initial_dir:
                initial_dir = settings_initial_dir
                logger.debug(f"[图片下载] 从 SettingsManager 读取初始目录: {initial_dir}")
            else:
                logger.debug(f"[图片下载] 从 WebView2 Preferences 读取初始目录: {initial_dir}")
            
            logger.info(f"[图片下载] 初始目录: {initial_dir}")

            # ========== 步骤 3: 生成建议的文件名（如果未提供）==========
            # 如果前端没有提供文件名，使用时间戳生成一个默认文件名
            if not suggested_filename:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                suggested_filename = f"image_{timestamp}.png"
                logger.debug(f"[图片下载] 自动生成文件名: {suggested_filename}")
            else:
                logger.debug(f"[图片下载] 使用建议文件名: {suggested_filename}")

            # 确保文件名有扩展名（如果用户提供的文件名没有扩展名，添加默认的 .png）
            if not os.path.splitext(suggested_filename)[1]:
                suggested_filename += ".png"
                logger.debug(f"[图片下载] 添加默认扩展名: {suggested_filename}")

            # ========== 步骤 4: 调用 tkinter.filedialog.asksaveasfilename() 显示对话框 ==========
            # 使用系统原生的文件保存对话框，让用户选择保存位置
            # 降级处理：如果 tkinter 不可用（例如无 GUI 环境），记录警告并返回错误
            try:
                logger.info("[图片下载] 打开文件保存对话框")
                logger.debug(f"[图片下载] 对话框参数 - 初始目录: {initial_dir}, 建议文件名: {suggested_filename}")

                # 显示文件保存对话框
                # - title: 对话框标题
                # - initialdir: 初始目录（上次保存的位置）
                # - initialfile: 建议的文件名
                # - defaultextension: 默认扩展名
                # - filetypes: 文件类型过滤器
                file_path = filedialog.asksaveasfilename(
                    title="保存图片",
                    initialdir=initial_dir,
                    initialfile=suggested_filename,
                    defaultextension=".png",
                    filetypes=[
                        ("PNG 图片", "*.png"),
                        ("JPEG 图片", "*.jpg;*.jpeg"),
                        ("GIF 图片", "*.gif"),
                        ("WebP 图片", "*.webp"),
                        ("所有文件", "*.*")
                    ]
                )
            except Exception as tk_error:
                # tkinter 不可用的情况（例如无 GUI 环境、tkinter 未安装等）
                logger.warning(f"[图片下载] tkinter 文件对话框不可用: {tk_error}")
                logger.warning("[图片下载] 降级处理：建议使用浏览器默认下载功能")
                return {
                    "success": False,
                    "message": "文件对话框不可用，请使用浏览器默认下载功能",
                    "error_code": "TKINTER_UNAVAILABLE"
                }

            # ========== 步骤 5: 处理用户取消的情况 ==========
            # 如果用户点击了"取消"按钮，file_path 会是空字符串
            # 这种情况下静默处理，不显示错误提示
            if not file_path:
                logger.info("[图片下载] 用户取消了保存操作")
                return {
                    "success": False,
                    "message": "用户取消",
                    "error_code": "USER_CANCELLED"
                }

            logger.info(f"[图片下载] 用户选择的保存路径: {file_path}")

            # ========== 步骤 6: 调用 download_image() 下载图片 ==========
            # 使用 image_downloader 模块下载图片到用户选择的路径
            logger.info("[图片下载] 开始下载图片到本地")
            download_success = image_downloader.download_image(image_url, file_path)

            if not download_success:
                logger.error("[图片下载] 图片下载失败")
                return {
                    "success": False,
                    "message": "下载失败，请重试",
                    "error_code": "DOWNLOAD_FAILED"
                }

            # ========== 步骤 7: 同步保存下载路径到两个位置 ==========
            # 1. 保存到 SettingsManager（应用配置）
            # 2. 保存到 WebView2 Preferences（浏览器配置）
            # 这样可以确保路径记忆功能在两个系统中都生效
            logger.debug("[图片下载] 同步保存下载路径到配置")
            
            # 保存到 SettingsManager
            settings_save_success = settings_manager.set_last_download_path(file_path)
            if settings_save_success:
                logger.info(f"[图片下载] ✅ 已更新 SettingsManager 配置: {os.path.dirname(file_path)}")
            else:
                logger.warning("[图片下载] ⚠️  保存到 SettingsManager 失败")
            
            # 保存到 WebView2 Preferences
            webview2_save_success = webview2_prefs.sync_from_file_path(file_path)
            if webview2_save_success:
                logger.info(f"[图片下载] ✅ 已更新 WebView2 Preferences: {os.path.dirname(file_path)}")
            else:
                logger.warning("[图片下载] ⚠️  保存到 WebView2 Preferences 失败")
            
            # 只要有一个保存成功就认为是成功的
            if not (settings_save_success or webview2_save_success):
                logger.warning("[图片下载] ⚠️  所有配置保存都失败（图片已成功保存）")

            # ========== 步骤 8: 返回成功结果 ==========
            logger.info(f"[图片下载] ===== 图片保存成功 =====")
            logger.info(f"[图片下载] 保存位置: {file_path}")
            return {
                "success": True,
                "message": "图片已保存",
                "saved_path": file_path
            }

        except PermissionError as e:
            # 权限错误：用户选择的路径没有写入权限
            logger.error(f"[图片下载] 权限错误: 没有写入权限")
            logger.debug(f"[图片下载] 异常详情: {e}")
            logger.debug(f"[图片下载] 错误堆栈:\n{traceback.format_exc()}")
            return {
                "success": False,
                "message": "没有写入权限，请选择其他位置",
                "error_code": "PERMISSION_DENIED"
            }
        except OSError as e:
            # 文件系统错误：磁盘空间不足、路径无效等
            # 特别检查磁盘空间不足的情况
            error_msg = str(e)
            if "No space left on device" in error_msg or "磁盘空间不足" in error_msg:
                logger.error("[图片下载] 磁盘空间不足")
                logger.debug(f"[图片下载] 异常详情: {e}")
                logger.debug(f"[图片下载] 错误堆栈:\n{traceback.format_exc()}")
                return {
                    "success": False,
                    "message": "磁盘空间不足",
                    "error_code": "DISK_FULL"
                }
            else:
                logger.error(f"[图片下载] 文件系统错误: {error_msg}")
                logger.debug(f"[图片下载] 错误堆栈:\n{traceback.format_exc()}")
                return {
                    "success": False,
                    "message": "保存失败，请查看日志",
                    "error_code": "UNKNOWN_ERROR"
                }
        except Exception as e:
            # 未知错误：记录详细信息以便调试
            logger.error(f"[图片下载] 未知错误: {e}")
            logger.error(f"[图片下载] 图片 URL: {image_url[:100]}{'...' if len(image_url) > 100 else ''}")
            logger.error(f"[图片下载] 错误堆栈:\n{traceback.format_exc()}")
            return {
                "success": False,
                "message": "保存失败，请查看日志",
                "error_code": "UNKNOWN_ERROR"
            }

    def inject_script_to_comfyui_iframe(self, script_content: str) -> dict:
        """
        注入脚本到 ComfyUI iframe
        
        该方法使用 pywebview 的 evaluate_js 方法，可以绕过浏览器的跨域限制。
        
        工作原理：
        1. 在主窗口的上下文中执行 JavaScript
        2. 查找 ComfyUI iframe
        3. 通过 contentDocument 创建 <script> 标签
        4. 将脚本内容插入到 iframe 的 <head> 中
        
        注意：
        - 这个方法只能在 pywebview 环境中使用
        - 脚本内容中的特殊字符需要转义
        
        Args:
            script_content: 要注入的 JavaScript 脚本内容
            
        Returns:
            dict: {
                "success": bool,
                "message": str
            }
        """
        try:
            logger.info("[脚本注入] ===== 开始注入脚本到 ComfyUI iframe =====")
            
            if not self._window:
                logger.error("[脚本注入] 错误：窗口对象不存在")
                return {
                    "success": False,
                    "message": "窗口对象不存在"
                }
            
            # 转义脚本内容中的特殊字符
            # 1. 反斜杠需要转义为 \\
            # 2. 反引号需要转义为 \`
            # 3. ${} 需要转义为 \${}
            escaped_script = script_content.replace('\\', '\\\\').replace('`', '\\`').replace('${', '\\${')
            
            logger.debug(f"[脚本注入] 脚本内容长度: {len(script_content)} 字符")
            logger.debug(f"[脚本注入] 转义后长度: {len(escaped_script)} 字符")
            
            # 构造注入脚本的 JavaScript 代码
            injection_js = f"""
            (function() {{
                console.log('[后端脚本注入] ===== 开始执行 =====');
                console.log('[后端脚本注入] 当前 URL:', window.location.href);
                
                // 查找 ComfyUI iframe
                const iframes = document.querySelectorAll('iframe');
                console.log('[后端脚本注入] 找到 iframe 数量:', iframes.length);
                
                const iframe = Array.from(iframes).find(
                    iframe => iframe.title === 'ComfyUI Workspace' || iframe.src.includes('8188')
                );
                
                if (!iframe) {{
                    console.error('[后端脚本注入] ❌ 找不到 ComfyUI iframe');
                    console.log('[后端脚本注入] 所有 iframe:', Array.from(iframes).map(f => ({{
                        title: f.title,
                        src: f.src
                    }})));
                    return false;
                }}
                
                console.log('[后端脚本注入] ✅ 找到 iframe');
                console.log('[后端脚本注入] iframe.src:', iframe.src);
                console.log('[后端脚本注入] iframe.title:', iframe.title);
                
                // 尝试访问 contentDocument
                try {{
                    console.log('[后端脚本注入] 尝试访问 contentDocument...');
                    const iframeDoc = iframe.contentDocument || iframe.contentWindow.document;
                    
                    if (!iframeDoc) {{
                        console.error('[后端脚本注入] ❌ 无法访问 contentDocument');
                        console.log('[后端脚本注入] iframe.contentDocument:', iframe.contentDocument);
                        console.log('[后端脚本注入] iframe.contentWindow:', iframe.contentWindow);
                        return false;
                    }}
                    
                    console.log('[后端脚本注入] ✅ 成功访问 contentDocument');
                    console.log('[后端脚本注入] iframeDoc.readyState:', iframeDoc.readyState);
                    console.log('[后端脚本注入] iframeDoc.URL:', iframeDoc.URL);
                    
                    // 检查脚本是否已经注入
                    let script = iframeDoc.getElementById('comfyui-download-script');
                    if (script) {{
                        console.log('[后端脚本注入] ⚠️  脚本已存在，先移除');
                        script.remove();
                    }}
                    
                    // 创建新的 <script> 标签
                    console.log('[后端脚本注入] 创建 <script> 标签...');
                    script = iframeDoc.createElement('script');
                    script.id = 'comfyui-download-script';
                    script.textContent = `{escaped_script}`;
                    
                    console.log('[后端脚本注入] 脚本内容长度:', script.textContent.length);
                    
                    // 插入到 <head> 中
                    const head = iframeDoc.head || iframeDoc.getElementsByTagName('head')[0];
                    if (!head) {{
                        console.error('[后端脚本注入] ❌ 找不到 <head> 标签');
                        console.log('[后端脚本注入] iframeDoc.documentElement:', iframeDoc.documentElement);
                        return false;
                    }}
                    
                    console.log('[后端脚本注入] ✅ 找到 <head> 标签');
                    head.appendChild(script);
                    console.log('[后端脚本注入] ✅ 脚本已插入到 <head>');
                    
                    // 验证脚本是否成功插入
                    const insertedScript = iframeDoc.getElementById('comfyui-download-script');
                    if (insertedScript) {{
                        console.log('[后端脚本注入] ✅✅✅ 脚本注入成功！');
                        return true;
                    }} else {{
                        console.error('[后端脚本注入] ❌ 脚本插入后无法找到');
                        return false;
                    }}
                    
                }} catch (error) {{
                    console.error('[后端脚本注入] ❌ 注入失败:', error.message);
                    console.error('[后端脚本注入] 错误堆栈:', error.stack);
                    return false;
                }}
            }})();
            """
            
            logger.debug("[脚本注入] 开始执行注入脚本")
            
            # 使用 pywebview 的 evaluate_js 方法执行脚本
            result = self._window.evaluate_js(injection_js)
            
            logger.debug(f"[脚本注入] evaluate_js 返回结果: {result}")
            
            if result:
                logger.info("[脚本注入] ✅ 脚本注入成功")
                return {
                    "success": True,
                    "message": "脚本注入成功"
                }
            else:
                logger.warning("[脚本注入] ⚠️  脚本注入失败（可能是跨域限制）")
                return {
                    "success": False,
                    "message": "脚本注入失败，可能是跨域限制"
                }
                
        except Exception as e:
            logger.error(f"[脚本注入] 异常: {e}")
            import traceback
            logger.error(f"[脚本注入] 错误堆栈:\n{traceback.format_exc()}")
            return {
                "success": False,
                "message": f"脚本注入异常: {str(e)}"
            }

    def get_system_monitor_data(self):
        """
        获取系统监控数据
        
        Returns:
            dict: 包含所有监控指标的字典
        """
        return self._system_monitor_controller.get_system_monitor_data()

    def get_monitor_data(self):
        """
        获取监控中心数据（新格式）
        
        Returns:
            dict: 包含 CPU、GPU、系统存储、网络、磁盘的监控数据
        """
        return self._system_monitor_controller.get_monitor_data()

    def toggle_floating_window(self, visible: bool):
        """
        切换悬浮窗显示状态
        
        Args:
            visible: 是否显示悬浮窗
            
        Returns:
            dict: 操作结果
        """
        return self._system_monitor_controller.toggle_floating_window(visible)

    def close_floating_window(self):
        """
        关闭悬浮窗
        
        Returns:
            dict: 操作结果
        """
        from backend.src.ui import floating_window_manager
        success = floating_window_manager.hide()
        return {"success": success}

    def resize_floating_window(self, width: int, height: int) -> dict:
        """
        调整悬浮窗尺寸
        
        Args:
            width: 宽度（像素）
            height: 高度（像素）
            
        Returns:
            dict: 操作结果
        """
        from backend.src.ui import floating_window_manager
        success = floating_window_manager.resize_window(width, height)
        return {"success": success}

    def floating_window_ready(self, width: int = None, height: int = None) -> dict:
        """
        悬浮窗前端渲染完成回调
        
        由悬浮窗前端在 React 渲染完成后调用，
        触发后端执行 finalize_setup() 完成窗口归位和显示。
        
        Args:
            width: 窗口宽度（可选）
            height: 窗口高度（可选）
        
        Returns:
            dict: 操作结果
        """
        from backend.src.ui import floating_window_manager
        import threading
        
        def _finalize():
            floating_window_manager.configure_and_show()
            floating_window_manager.finalize_setup(width, height)
        
        threading.Thread(target=_finalize, daemon=True).start()
        return {"success": True}

    def get_floating_window_position(self):
        """
        获取悬浮窗位置
        
        Returns:
            dict: 包含位置的响应
        """
        return self._settings_manager.get_floating_window_position()

    def save_floating_window_position(self, x: int, y: int):
        """
        保存悬浮窗位置
        
        Args:
            x: X 坐标
            y: Y 坐标
            
        Returns:
            dict: 操作结果
        """
        return self._settings_manager.save_floating_window_position(x, y)

    def get_floating_window_visible(self):
        """
        获取悬浮窗可见状态
        
        Returns:
            dict: 包含可见状态的响应
        """
        return self._system_monitor_controller.get_floating_window_visible()

    def get_floating_window_settings(self):
        """
        获取悬浮窗设置
        
        Returns:
            dict: 包含设置的响应
        """
        return self._system_monitor_controller.get_floating_window_settings()

    def update_floating_window_settings(self, settings: dict):
        """
        更新悬浮窗设置
        
        Args:
            settings: 悬浮窗设置（opacity, visibleItems, itemOrder）
            
        Returns:
            dict: 操作结果
        """
        return self._system_monitor_controller.update_floating_window_settings(settings)

    def get_hardware_info(self):
        """
        获取硬件信息
        
        Returns:
            dict: 包含 CPU 和 GPU 信息的响应
        """
        return self._system_monitor_controller.get_hardware_info()

    def get_network_interface_name(self):
        """
        获取活动网络接口名称
        
        Returns:
            dict: 包含网络接口名称的响应
        """
        return self._system_monitor_controller.get_network_interface_name()

    def get_hardware_monitor_status(self):
        """
        获取硬件监控状态
        
        Returns:
            dict: 包含硬件监控状态的响应
        """
        return self._system_monitor_controller.get_hardware_monitor_status()

    def get_folder_shortcuts(self):
        """
        获取文件夹快捷方式配置
        
        Returns:
            dict: 包含快捷方式列表的响应
        """
        return self._folder_shortcut_controller.get_folder_shortcuts()

    def save_folder_shortcuts(self, shortcuts):
        """
        保存文件夹快捷方式配置
        
        Args:
            shortcuts: 快捷方式列表
            
        Returns:
            dict: 操作结果
        """
        return self._folder_shortcut_controller.save_folder_shortcuts(shortcuts)

    def open_folder(self, path):
        """
        在文件管理器中打开文件夹
        
        Args:
            path: 文件夹路径
            
        Returns:
            dict: 操作结果
        """
        return self._folder_shortcut_controller.open_folder(path)

    def validate_folder_path(self, path):
        """
        验证文件夹路径是否有效
        
        Args:
            path: 文件夹路径
            
        Returns:
            dict: 验证结果
        """
        return self._folder_shortcut_controller.validate_folder_path(path)

    def browse_folder_for_shortcut(self):
        """
        打开系统文件夹选择器（用于文件夹快捷方式）
        
        Returns:
            dict: 选择结果
        """
        return self._folder_shortcut_controller.browse_folder(self._window)

    def open_log_file(self, log_file_path: str):
        """
        打开日志文件
        
        Args:
            log_file_path: 日志文件路径
            
        Returns:
            dict: 操作结果
        """
        try:
            import os
            import subprocess
            from pathlib import Path
            
            log_path = Path(log_file_path)
            
            # 检查文件是否存在
            if not log_path.exists():
                return {
                    'success': False,
                    'message': f'日志文件不存在: {log_file_path}'
                }
            
            # 使用系统默认程序打开文件
            if os.name == 'nt':  # Windows
                os.startfile(str(log_path))
            elif os.name == 'posix':  # macOS/Linux
                if sys.platform == 'darwin':  # macOS
                    subprocess.run(['open', str(log_path)])
                else:  # Linux
                    subprocess.run(['xdg-open', str(log_path)])
            
            return {
                'success': True,
                'message': '已打开日志文件'
            }
        
        except Exception as e:
            logger.error(f"[API] 打开日志文件失败: {str(e)}")
            return {
                'success': False,
                'message': f'打开日志文件失败: {str(e)}'
            }

    def _get_window_hwnd(self) -> int:
        """取主窗口真实的 Win32 句柄，失败返回 0。

        window.gui 是 pywebview 的 winforms 模块对象，没有 hwnd 属性；而按标题
        FindWindowW 会命中任务栏为应用创建的 Windows.Internal.Shell.TabProxyWindow
        （属于 explorer 进程），消息发过去静默无效。所以只认 native Form 的句柄，
        兜底也必须枚举本进程自己的顶层窗口，不能只按标题取第一个匹配。
        """
        # 本实例句柄在窗口创建后即被捕获并存入模块级变量，关闭动作只认它
        from backend.src.utils.window_identity import get_main_window_hwnd

        hwnd = get_main_window_hwnd()
        if hwnd:
            return hwnd

        if self._window is None:
            return 0

        try:
            handle = self._window.native.Handle
            hwnd = int(handle.ToInt32() if hasattr(handle, "ToInt32") else handle)
        except Exception:
            hwnd = 0

        if hwnd:
            from backend.src.utils.window_identity import set_main_window_hwnd
            set_main_window_hwnd(hwnd)
            return hwnd

        # 兜底仍只枚举本进程自己的窗口（不跨进程、不用 FindWindowW）
        try:
            from backend.src.utils.window_bounds import find_window_by_title
            hwnd = find_window_by_title("Comfyui-Box", max_retries=1, retry_interval=0, exclude=("Floating",)) or 0
            if hwnd:
                from backend.src.utils.window_identity import set_main_window_hwnd
                set_main_window_hwnd(hwnd)
            return hwnd
        except Exception as e:
            logger.debug(f"[_get_window_hwnd] 兜底查找句柄失败: {e}")
            return 0

    def _close_app_fallback(self):
        """未注册收尾钩子时的兜底关闭（脚本/测试场景）"""
        try:
            from backend.src.ui import floating_window_manager
            floating_window_manager.destroy()
        except Exception as e:
            logger.debug(f"[closeApp] 关闭悬浮窗时出错: {str(e)}")
        
        try:
            from backend.src.ui import system_tray_manager
            system_tray_manager.destroy()
        except Exception as e:
            logger.debug(f"[closeApp] 销毁托盘图标时出错: {str(e)}")
        
        try:
            process = self._comfyui_process_provider()
            if process and process.is_running:
                try:
                    process.stop()
                except Exception as e:
                    logger.warning(f"[closeApp] 关闭 ComfyUI 进程时出错: {str(e)}")
        except Exception as e:
            logger.warning(f"[closeApp] 检查 ComfyUI 进程时出错: {str(e)}")
        
        try:
            self._system_monitor_controller.close()
        except Exception as e:
            logger.debug(f"[closeApp] 清理硬件监控资源时出错: {str(e)}")
        
        if self._window:
            try:
                import ctypes
                hwnd = self._get_window_hwnd()
                if hwnd:
                    ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)
                else:
                    self._window.destroy()
            except Exception as e:
                logger.warning(f"[closeApp] PostMessage 关闭失败，回退 destroy: {e}")
                self._window.destroy()

    def _get_settings_window_size(self):
        """从配置文件获取窗口大小（返回物理像素），失败时使用默认值
        
        注意：前端以 CSS 像素保存窗口大小到 settings，
        此处乘以 _dpi_scale 转换为物理像素，
        与 _window_state（通过 GetWindowRect 获取，天然是物理像素）保持一致。
        """
        try:
            settings_result = self._settings_manager.get_settings()
            if settings_result.get('success') and settings_result.get('settings'):
                window_size = settings_result['settings'].get('appearance', {}).get('windowSize', '1680x1080')
                width_str, height_str = window_size.split('x')
                return round(int(width_str) * self._dpi_scale), round(int(height_str) * self._dpi_scale)
        except Exception as e:
            logger.error(f"[窗口尺寸] 读取配置失败: {e}")
        return round(1680 * self._dpi_scale), round(1080 * self._dpi_scale)

    def _save_window_rect(self, hwnd):
        """保存窗口位置和大小"""
        try:
            from backend.src.utils.window_bounds import get_window_rect
            
            rect = get_window_rect(hwnd)
            if rect:
                left, top, right, bottom = rect
                self._window_state = {
                    'x': left,
                    'y': top,
                    'width': right - left,
                    'height': bottom - top
                }
                logger.debug(f"[保存窗口位置] 成功: {self._window_state}")
            else:
                logger.warning("[保存窗口位置] 无法获取窗口矩形")
        except Exception as e:
            logger.error(f"[保存窗口位置] 失败: {e}")

    def _maximize_fallback(self):
        """降级方案：使用 pywebview API 模拟最大化
        
        注意：pywebview 的 move()/resize() 使用逻辑像素，
        而 _window_state 和 _get_settings_window_size() 使用物理像素，
        需要进行 DPI 转换。
        """
        try:
            import tkinter as tk
            
            if self._is_maximized:
                width, height = self._get_settings_window_size()
                logical_width = round(width / self._dpi_scale)
                logical_height = round(height / self._dpi_scale)
                logger.debug(f"[降级方案] 从设置获取窗口大小: {width}x{height} (逻辑: {logical_width}x{logical_height})")
                if self._window_state:
                    logical_x = round(self._window_state['x'] / self._dpi_scale)
                    logical_y = round(self._window_state['y'] / self._dpi_scale)
                    self._window.move(logical_x, logical_y)
                else:
                    self._window.move(100, 100)
                self._window.resize(logical_width, logical_height)
                self._is_maximized = False
            else:
                saved_width, saved_height = self._get_settings_window_size()
                logical_saved_width = round(saved_width / self._dpi_scale)
                logical_saved_height = round(saved_height / self._dpi_scale)
                logger.debug(f"[降级方案] 从设置获取窗口大小: {saved_width}x{saved_height} (逻辑: {logical_saved_width}x{logical_saved_height})")
                
                self._window_state = {
                    'x': round(100 * self._dpi_scale),
                    'y': round(100 * self._dpi_scale),
                    'width': saved_width,
                    'height': saved_height
                }
                
                root = tk.Tk()
                screen_width = root.winfo_screenwidth()
                screen_height = root.winfo_screenheight()
                root.destroy()
                
                taskbar_height = 40
                self._window.move(0, 0)
                self._window.resize(screen_width, screen_height - taskbar_height)
                self._is_maximized = True
                
        except Exception as e:
            logger.error(f"[降级方案] 失败: {e}")

    def _start_window_move_listener(self):
        """启动窗口移动监听（后台线程）"""
        def listen_for_window_move():
            """监听窗口移动的后台线程"""
            try:
                import ctypes
                import time
                from backend.src.utils.window_bounds import RECT, get_window_rect
                
                # 监听器线程已启动（不输出日志，避免干扰）
                
                user32 = ctypes.windll.user32
                
                # 等待窗口创建完成（最多等待 5 秒）
                hwnd = None
                for attempt in range(50):  # 50 次 * 0.1 秒 = 5 秒
                    hwnd = self._get_window_hwnd()
                    if hwnd:
                        break
                    time.sleep(0.1)

                if not hwnd:
                    logger.warning("[窗口监听] 无法获取窗口句柄，监听器退出")
                    return
                
                # 成功获取窗口句柄（不输出日志，避免干扰）
                
                last_rect = None
                is_dragging = False
                VK_LBUTTON = 0x01  # 左键虚拟键码
                
                # 拖动异常检测变量
                drag_anomaly_detected = False
                drag_anomaly_start_time = None
                ANOMALY_THRESHOLD = 0.1  # 100ms
                
                while not self._stop_listener:
                    try:
                        # 只在最大化状态下监听
                        if self._is_maximized:
                            # 获取当前窗口位置
                            rect = RECT()
                            user32.GetWindowRect(hwnd, ctypes.pointer(rect))
                            
                            # 检查鼠标左键状态
                            is_left_button_down = user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000
                            
                            # 检测窗口移动
                            if last_rect:
                                dx = abs(rect.left - last_rect.left)
                                dy = abs(rect.top - last_rect.top)
                                
                                if dx > 1 or dy > 1:
                                    # 检测到移动
                                    if not is_dragging:
                                        is_dragging = True
                                    last_rect = rect
                                    
                                    # 异常检测：窗口在移动但鼠标已释放
                                    if not is_left_button_down:
                                        if not drag_anomaly_detected:
                                            drag_anomaly_detected = True
                                            drag_anomaly_start_time = time.time()
                                        elif time.time() - drag_anomaly_start_time > ANOMALY_THRESHOLD:
                                            # 确认异常，尝试自动修复
                                            logger.warning("[拖动异常] 检测到拖动异常，尝试自动释放鼠标")
                                            self._handle_drag_anomaly(hwnd)
                                            drag_anomaly_detected = False
                                            drag_anomaly_start_time = None
                                    else:
                                        drag_anomaly_detected = False
                                        drag_anomaly_start_time = None
                                        
                                elif is_dragging and not is_left_button_down:
                                    # 拖动结束（窗口停止移动且鼠标左键已释放）
                                    self._restore_on_move(hwnd)
                                    is_dragging = False
                                    last_rect = None
                                    drag_anomaly_detected = False
                                    drag_anomaly_start_time = None
                                    continue
                            else:
                                last_rect = rect
                        else:
                            last_rect = None
                            is_dragging = False
                            drag_anomaly_detected = False
                            drag_anomaly_start_time = None
                        
                        # 20ms 检查一次（更快的响应）
                        time.sleep(0.02)
                        
                    except Exception as e:
                        logger.error(f"[窗口监听] 循环异常: {e}")
                        time.sleep(0.1)
                
                # 监听器线程已停止（不输出日志，避免干扰）
                
            except Exception as e:
                logger.error(f"[窗口监听] 线程异常: {e}")
                import traceback
                traceback.print_exc()
        
        # 启动后台线程
        listener_thread = threading.Thread(target=listen_for_window_move, daemon=True)
        listener_thread.start()

    def _restore_on_move(self, hwnd):
        """窗口移动时还原"""
        try:
            import ctypes
            from backend.src.utils.window_bounds import POINT, MONITORINFO
            
            user32 = ctypes.windll.user32
            
            cursor_pos = POINT()
            user32.GetCursorPos(ctypes.pointer(cursor_pos))
            
            saved_width, saved_height = self._get_settings_window_size()
            logger.debug(f"[拖动还原] 从设置获取窗口大小: {saved_width}x{saved_height}")
            
            new_x = round(cursor_pos.x - saved_width / 2)
            new_y = round(cursor_pos.y - saved_height / 2)
            
            # 获取鼠标当前所在的显示器
            hmonitor = user32.MonitorFromPoint(cursor_pos, 2)  # MONITOR_DEFAULTTONEAREST = 2
            
            # 获取该显示器的工作区信息
            monitor_info = MONITORINFO()
            monitor_info.cbSize = ctypes.sizeof(MONITORINFO)
            user32.GetMonitorInfoW(hmonitor, ctypes.pointer(monitor_info))
            
            # 使用鼠标所在显示器的工作区
            work_area = monitor_info.rcWork
            
            logger.debug(f"[拖动还原] 鼠标位置: ({cursor_pos.x}, {cursor_pos.y})")
            logger.debug(f"[拖动还原] 目标显示器工作区: ({work_area.left}, {work_area.top}) - ({work_area.right}, {work_area.bottom})")
            
            # 限制 x 坐标
            if new_x < work_area.left:
                new_x = work_area.left
            elif new_x + saved_width > work_area.right:
                new_x = work_area.right - saved_width
            
            # 限制 y 坐标
            if new_y < work_area.top:
                new_y = work_area.top
            elif new_y + saved_height > work_area.bottom:
                new_y = work_area.bottom - saved_height
            
            self._is_maximized = False
            self._window_state = None
            
            GWL_STYLE = -16
            WS_MAXIMIZE = 0x01000000
            SWP_FRAMECHANGED = 0x0020
            SWP_NOZORDER = 0x0004
            
            style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            if style & WS_MAXIMIZE:
                style &= ~WS_MAXIMIZE
                user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
            
            user32.SetWindowPos(hwnd, None, new_x, new_y, saved_width, saved_height, SWP_FRAMECHANGED | SWP_NOZORDER)
            
            logger.debug(f"[拖动还原] 窗口已还原到: ({new_x}, {new_y}), 大小: {saved_width}x{saved_height}")
            
        except Exception as e:
            logger.error(f"[窗口监听] 还原失败: {e}")
            import traceback
            traceback.print_exc()

    def _handle_drag_anomaly(self, hwnd):
        """处理拖动异常：尝试自动释放鼠标"""
        try:
            import ctypes
            import time
            
            user32 = ctypes.windll.user32
            
            # 方法 1：ReleaseCapture
            user32.ReleaseCapture()
            logger.debug("[拖动异常] 已调用 ReleaseCapture")
            
            # 方法 2：发送 WM_CANCELMODE 取消模态循环
            WM_CANCELMODE = 0x001F
            user32.PostMessageW(hwnd, WM_CANCELMODE, 0, 0)
            logger.debug("[拖动异常] 已发送 WM_CANCELMODE")
            
            # 方法 3：发送 WM_LBUTTONUP 模拟鼠标释放
            WM_LBUTTONUP = 0x0202
            user32.PostMessageW(hwnd, WM_LBUTTONUP, 0, 0)
            logger.debug("[拖动异常] 已发送 WM_LBUTTONUP")
            
            # 方法 4：枚举子窗口并发送释放消息
            def enum_child_windows_callback(child_hwnd, lparam):
                user32.PostMessageW(child_hwnd, WM_CANCELMODE, 0, 0)
                user32.PostMessageW(child_hwnd, WM_LBUTTONUP, 0, 0)
                return True
            
            EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            user32.EnumChildWindows(hwnd, EnumWindowsProc(enum_child_windows_callback), 0)
            logger.debug("[拖动异常] 已向子窗口发送释放消息")
            
            # 等待 50ms 让消息处理完成
            time.sleep(0.05)
            
            # 检查是否释放成功：获取当前窗口位置，看是否还在移动
            from backend.src.utils.window_bounds import RECT
            
            rect1 = RECT()
            user32.GetWindowRect(hwnd, ctypes.pointer(rect1))
            time.sleep(0.1)
            rect2 = RECT()
            user32.GetWindowRect(hwnd, ctypes.pointer(rect2))
            
            is_still_moving = (abs(rect1.left - rect2.left) > 1 or abs(rect1.top - rect2.top) > 1)
            
            if is_still_moving:
                # 自动释放失败，通知前端显示 Toast
                logger.warning("[拖动异常] 自动释放失败，通知前端显示 Toast")
                self._show_drag_error_toast()
            else:
                logger.info("[拖动异常] 自动释放成功")
                
        except Exception as e:
            logger.error(f"[拖动异常] 处理失败: {e}")
            import traceback
            traceback.print_exc()
            # 异常情况下也通知前端
            self._show_drag_error_toast()

    def _show_drag_error_toast(self):
        """通知前端显示拖动错误提示"""
        try:
            if self._window:
                js_code = """
                if (window.showDragErrorToast) {
                    window.showDragErrorToast();
                }
                """
                self._window.evaluate_js(js_code)
                logger.debug("[拖动异常] 已通知前端显示 Toast")
        except Exception as e:
            logger.error(f"[拖动异常] 通知前端失败: {e}")

    def _native_window_ui_dispatch(self):
        """返回把回调封送到 UI 线程的执行器；拿不到原生窗口时返回 None。"""
        native_form = getattr(self._window, "native", None)
        if native_form is None:
            return None
        from System import Func, Type

        def _dispatch(callback):
            native_form.Invoke(Func[Type](callback))

        return _dispatch

    def _persist_window_size_after_resize(self, hwnd: int):
        """原生缩放结束后把窗口尺寸（逻辑像素）写回设置。"""
        try:
            from backend.src.utils.window_bounds import get_window_rect

            rect = get_window_rect(hwnd)
            if not rect:
                logger.warning("[窗口缩放] 无法获取缩放后的窗口矩形")
                return
            left, top, right, bottom = rect
            logical_width = round((right - left) / self._dpi_scale)
            logical_height = round((bottom - top) / self._dpi_scale)
            result = self._settings_manager.update_settings(
                {"appearance": {"windowSize": f"{logical_width}x{logical_height}"}}
            )
            if not result.get("success"):
                logger.warning(f"[窗口缩放] 保存窗口尺寸失败: {result.get('message')}")
                return
            logger.info(f"[窗口缩放] 窗口尺寸已保存: {logical_width}x{logical_height}")
        except Exception as e:
            logger.warning(f"[窗口缩放] 保存窗口尺寸异常: {e}")
