"""前端 API 路由 Mixin 包。

每个领域一个路由文件，只包含单行转发方法：
Api 继承这些 Mixin 以获得扁平的前端入口（window.pywebview.api.<method>()），
真正的实现位于 backend/src/bridge/domains/。
"""
