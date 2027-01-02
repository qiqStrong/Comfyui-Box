# Bridge API 领域分层（api-domains）

> 状态：七域全部迁移完成；`api.py` 仅剩组合根与生命周期接线（214 行，2026-12-24 复核）。
> 原则：单维度、MECE、最多 3 层。

## 分层结构

```
第 1 层  入口层  bridge/api.py（Api 组合根） + bridge/routes/<domain>_routes.py（路由 Mixin）
第 2 层  领域层  bridge/domains/<domain>_domain.py（一个域一个文件、一个类）
第 3 层  能力组  （方法按组聚集，不再建子包）
```

- 唯一维度：**业务能力归属**（一个能力只能属于一个域，跨域调用不新增暴露路由）。
- 前端入口保持扁平：`window.pywebview.api.<method>()`；`Api` 继承七个 `*Routes` Mixin，
  pywebview 按 `dir()` 扫描实例，继承方法同样暴露，方法名与签名不变。
- 领域对象由 `Api` 以私有属性持有（`self._xxx_domain`），避免被 pywebview 递归暴露为嵌套命名空间。
- `Api` 自身只保留：`__init__`（控制器/领域对象创建与注入）、`set_window`（生命周期接线）、
  少量兼容属性/私有包装（`_comfyui_process`、`_frontend_heartbeat_received`、`_restart_requested`、`_get_window_hwnd`）。

## 七大领域

| 领域 | 路由文件 | 领域文件 / 类 | 公共方法 |
|---|---|---|---|
| AI 助手 | `routes/ai_routes.py` | `domains/ai_domain.py` / `AIDomain` | 32 |
| 插件与市场 | `routes/plugin_routes.py` | `domains/plugin_domain.py` / `PluginMarketDomain` | 46 |
| 内容资源 | `routes/content_routes.py` | `domains/content_domain.py` / `ContentDomain` | 121 |
| 应用设置与维护 | `routes/system_routes.py` | `domains/system_domain.py` / `SystemDomain` | 68 |
| 环境与运行时 | `routes/environment_routes.py` | `domains/environment_domain.py` / `EnvironmentDomain` | 97 |
| 窗口与桌面外壳 | `routes/window_routes.py` | `domains/window_domain.py` / `WindowDomain` | 60 |
| Tela 引擎配置 | `routes/tela_routes.py` | `domains/tela_domain.py` / `TelaDomain` | 20 |

合计 **444** 个公共方法（2026-12-24 实测：按各领域类非下划线方法统计，契约测试逐方法校验）。

边界规则：

- 谁的配置谁拥有：环境加速配置归环境域，全局设置归设置域；
- 翻译设置与执行都在设置域；
- 插件管理与市场同属插件域；
- 版本/依赖/救援/ComfyUI 启停都在环境域（都是维护 ComfyUI 运行环境）；
- 通用桌面壳能力（窗口/托盘/对话框/图片另存/iframe/监控窗/快捷方式/应用信息/`open_log_file`/`open_html_preview`（工作台空白弹窗内容写临时页并打开））归窗口与桌面外壳域；
- 插件任务队列（安装/更新/切换/卸载/启停/依赖/远端/批量更新的异步提交 `submit_*`、队列快照 `get_plugin_tasks` / `get_install_tasks`、取消 `cancel_plugin_task`）归插件域；
- 百度翻译用量查询 `get_baidu_usage` 与翻译设置、翻译执行同属应用设置与维护域；
- Tela 引擎的安装/更新、参数配置与模型目录管理归 Tela 引擎配置域（不并入环境域：tela 是独立引擎，不维护 ComfyUI 运行环境）。

## 跨域与状态约定

- `ContentDomain` 持有 `_window`（`lora_pull_from_civitai`）与 `_node_map_init_started` 状态；
- `SystemDomain` 持有 `_commit_time_cache`、`_restart_requested`、`_window`，并通过注入的 `window_domain`
  清理窗口尺寸变更后的最大化状态；
- `EnvironmentDomain` 持有 `_comfyui_process`、`_window`、`_dependencies_update_started`；
  `Api` 的 `_comfyui_process` 属性转发到该域，`WindowDomain` 通过 `comfyui_process_provider` 回调获取进程；
- `WindowDomain` 持有全部窗口状态（`_window`、`_window_state`、`_is_maximized`、`_is_fullscreen`、`_dpi_scale`、
  拖动监听状态、退出/关闭回调、心跳标记）及全部窗口私有 helper；
- 领域类依赖全部通过仅关键字构造函数注入；领域间协作通过注入对方实例（如 `SystemDomain` → `WindowDomain`）。

## 新增端点的唯一流程

1. 先判定归属域（对表，不新增域、不跨域挂两个入口）；
2. 在对应领域类里实现完整逻辑；
3. 在对应 `bridge/routes/<domain>_routes.py` 的 Mixin 加一行 `return self._<domain>.<同名方法>(...)`；
4. `api.py` 无需改动（`Api` 已继承该 Mixin）；
5. 不满足以上约束的改动由 `tests/unit/bridge/test_domains_contract.py` 拦下。

## 契约测试

`source-code/backend/tests/unit/bridge/test_domains_contract.py` 校验：

- 每个领域公共方法都在 `Api` 上暴露，且 `Api` 公共方法集合 = 领域方法并集 + `set_window`；
- 路由 Mixin 全部被 `Api` 继承，方法签名与领域类一致；
- 每个路由方法体只有一条 `return self._<domain>.<同名方法>(...)`，参数完全透传；
- 领域公共方法名跨域唯一（MECE）；
- 领域实例均为 `Api.__init__` 中赋值的私有属性。


## 错误返回约定（既有保留，新增统一）

既有端点由各控制器/领域方法历史演进而来，错误字段存在 `error`、`error_message`、`message` 三种键名，
前端已按方法兼容读取，**本轮不做大规模契约修改**。约定：

- 新增领域方法（或新路由）统一返回 `{"success": False, "error": "<可读错误>"}`；
  需要提示用户可操作信息时附加 `message`，不再新增 `error_message` 字段；
- 直接透传既有控制器方法时保持其原返回结构，不在路由层改写；
- 后续若做统一响应包装，需与前端同步迁移，届时在本文更新字段映射表。

## 静态检查与契约测试

- `source-code/scripts/check_undefined_names.py`：离线 F821 等价扫描（backend/src + main.py），CI `quality.yml` 执行；
- `source-code/backend/tests/unit/bridge/test_domains_contract.py`：除结构/签名外，使用 `MagicMock` 领域对象逐一
  调用全部 444 个路由方法，校验仅访问领域对象、参数完整透传、返回值透传。
