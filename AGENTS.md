# AGENTS.md

> 本文件是本仓库对 AI 编码代理的强制指令。开始任何工作前必须完整读取并遵守。
>
> **最后核验**：2026-12-23
> **版本号**：本文不记录具体值，唯一事实来源是 `source-code/comfyui_box_version.py`

---

## 目录

- [0. 文档维护原则](#0-文档维护原则)
- [1. 项目概述](#1-项目概述)
- [2. 快速开始](#2-快速开始)
- [3. 架构设计](#3-架构设计)
- [4. 开发规范](#4-开发规范)
- [5. 安全设计](#5-安全设计)
- [6. 测试与构建](#6-测试与构建)
- [7. 环境管理](#7-环境管理)
- [8. 常见问题](#8-常见问题)
- [附录](#附录)

---

## 0. 文档维护原则

本文件的失效方式不是"写错了"，而是"写对了但后来变了"。因此内容按变更频率分级：

| 级别 | 内容类型 | 举例 | 写法要求 |
|---|---|---|---|
| **A 稳定约束** | 架构分层、强制禁令、安全底线、流程顺序、目录职责 | "Git 操作必须走 `GitManager`" | 可以直接写死 |
| **B 易变事实** | 版本号、依赖精确版本、质量基线数字、端口、文件路径与类名 | `__version__`、ESLint 错误数 | **只写唯一来源或核实命令，不写具体值** |
| **C 实现细节** | 加密算法、掩码格式、阈值常量、默认参数 | 解压上限、掩码位数 | **只写原则，指向实现文件** |

**铁律**：B、C 类信息若必须出现，须同时给出核实命令或唯一来源路径。给不出，就不要写。

**提交前自检**：

```bash
grep -n "__version__" source-code/comfyui_box_version.py          # 版本真源
git ls-files --error-unmatch <本文引用的文件>                      # 引用文件是否入库
cd source-code/backend && .venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q
```

---

## 1. 项目概述

Comfyui-Box 是一个为 ComfyUI 设计的 Windows 桌面管理平台，核心目标是治理和优化 ComfyUI 生态（环境、插件、工作流、资产）。

### 技术栈（约束级）

| 层级 | 技术选型 | 硬约束（不可随意变更） |
|---|---|---|
| 前端 | React + TypeScript + Vite + TailwindCSS | React 19 / Vite 7 的 API 语义；Node ≥ 20.19 或 ≥ 22.12（无强制载体：package.json 未声明 engines，CI quality.yml 用 node-version '20'，仅作建议） |
| 后端 | Python + Flask + pywebview | **Python 3.12.x**；3.13+ 未验证（`distutils` 已移除，会破坏 GPUtil） |
| 桌面 | pywebview + Edge WebView2 | 仅 Windows；强制 `gui='edgechromium'` |
| 版本控制 | Git | 由首次启动引导获取，不随安装包分发 |

> 精确版本以 `source-code/frontend/package.json`、`source-code/backend/requirements.txt`、`requirements-test.txt` 为准。本文不记录补丁版本。

### 核心功能

- **环境管理**：多 ComfyUI 环境扫描、验证、启动
- **插件市场与插件管理**：搜索、安装、依赖分析与冲突检测；安装/更新/切换/卸载/启停/依赖安装统一走异步插件任务池（同插件串行、跨插件有界并发）
- **多引擎翻译**：Google / LLM / 百度翻译（百度密钥加密存储、本地用量统计）
- **AI 助手**：多模型支持（DeepSeek、Ollama、智谱等）+ 联网搜索
- **工作流解析**：导入、分析、可视化 ComfyUI 工作流
- **资产库**：图片/视频管理、NSFW 检测、批量操作、转入提示词库
- **提示词库**：提示词管理与生成参数复用
- **版本管理**：ComfyUI 版本列表、切换与回滚（基于 Git）

---

## 2. 快速开始

### 环境前置

**系统运行库**：.NET 8 Desktop Runtime、Edge WebView2 Runtime、VC++ 2015-2022 x64

**开发工具**：Python 3.12.x、Node.js 20.19+ / 22.12+（无强制载体：package.json 未声明 engines，CI quality.yml 用 node-version '20'，仅作建议）

### 首次启动

```powershell
# 1. 克隆
git clone https://github.com/qiqStrong/Comfyui-Box.git
cd Comfyui-Box/source-code

# 2. 构建前端（必须先做，否则进不去主界面）
cd frontend
npm ci
npm run build          # 产物输出到 source-code/dist/

# 3. 安装后端依赖（务必指定 3.12）
cd ../backend
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 4. 启动
python main.py         # dev 环境，端口 5002
```

### 常用命令

| 目的 | 命令 | 工作目录 |
|---|---|---|
| 启动 dev | `python main.py` | `source-code/backend` |
| 启动 test | `python main.py --env test` | `source-code/backend` |
| 前端 HMR | `npm run dev` | `source-code/frontend` |
| 前端生产构建 | `npm run build` | `source-code/frontend` |
| 前端测试（一次性） | `npm run test:run` | `source-code/frontend` |
| 前端类型检查 | `npx tsc --noEmit` | `source-code/frontend` |
| 后端单元测试 | `.venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q` | `source-code/backend` |
| 打包 | `.\build.ps1 -Version "1.0.x"` | `source-code` |

> `npm run test` 是 **watch 模式**，不要用于 CI 或基线统计。
> `-o addopts=""` 用于覆盖 `pyproject.toml` 里的 `-v -s --color=yes`，否则结果会被输出淹没。

---

## 3. 架构设计

### 分层

```
┌─────────────────────────────────────────┐
│           前端（React 19）               │
│   pages / components / stores / api     │
└─────────────┬───────────────────────────┘
              │ pywebview bridge
              │ window.pywebview.api.*()
┌─────────────▼───────────────────────────┐
│     桥接层（bridge/api.py + controllers）│
└─────────────┬───────────────────────────┘
              │
┌─────────────▼───────────────────────────┐
│  核心业务层（core/：env / plugin / ai /   │
│  dependency / gallery / prompt_library） │
└─────────────┬───────────────────────────┘
              │
┌─────────────▼───────────────────────────┐
│   系统层（file / git / process / http）   │
└─────────────────────────────────────────┘
```

### 目录结构

**这一节是路径与资源的唯一权威来源，其他章节不再重复路径规范。**

```
source-code/
├── frontend/                  # React 前端源码
│   ├── src/
│   │   ├── pages/            # 页面
│   │   ├── components/       # UI 组件
│   │   ├── stores/           # Zustand 状态
│   │   ├── api/              # 桥接封装（新代码优先走这里）
│   │   ├── services/         # 业务服务
│   │   ├── router/           # 路由
│   │   └── test/             # 测试环境初始化（唯一入口）
│   └── vite.config.ts        # publicDir → ../resource/img，outDir → ../dist
│
├── backend/                   # Python 后端
│   ├── main.py               # 应用入口
│   ├── src/
│   │   ├── bridge/           # 桥接层（api.py 组合根 + routes/ 路由 Mixin + domains/ 领域实现 + controllers/）
│   │   ├── core/             # 核心业务
│   │   ├── gallery/          # 资产库
│   │   ├── ui/               # 原生窗口 / 托盘 / 引导
│   │   └── utils/            # 工具（paths / logger / http_server …）
│   ├── tests/                # unit / integration / manual / properties
│   ├── updater/              # 独立更新器包
│   └── lib/                  # 随包依赖（webview2_netcore/*.dll，刻意入库）
│                             # （内置 MinGit 已于 2026-12 移除，见 8.3；首次启动可按需下载或走系统 Git）
│
├── resource/                  # ★ 随包静态资源（唯一合法位置）
│   ├── img/                  # 前端 /img/* 的映射源
│   └── config/               # deploy*.json、core_nodes.json 等
│
├── dist/                      # ★ 前端构建产物（不入库）
├── run/<env>/                 # 运行数据：日志 / 缓存 / WebView2（按环境隔离）
├── data/                      # 默认用户数据根：资产库 / 提示词 / DB / secrets
├── scripts/                   # 开发与运维脚本（含 fixtures 假数据）
├── build_scripts/             # 构建脚本与打包产物
└── build.ps1                  # 构建主入口
```

**路径与资源约束**：

1. 静态资源只能放在 `source-code/resource/`，通过 `vite.config.ts` 的 `publicDir` 暴露为 `/img/*`
2. Python 侧取路径必须用 `src/utils/paths.py` 的 `get_resource_*()`，不得手拼字符串
3. 禁止在 `backend/`、`frontend/public/`、仓库根另立图片或模型文件
4. `dist/`、`build/`、`frontend/coverage/` 属构建产物，不入库（规则见 `source-code/.gitignore`）
5. `backend/lib/` 下的 dll 是刻意跟踪的依赖，**不要**批量清理

### 数据流示例：启动 ComfyUI 环境

```
用户点击"启动"
  ↓
前端：window.pywebview.api.start_comfyui(env_id)
  ↓
桥接：bridge/api.py::start_comfyui()
  ↓
业务：core/process_manager.py::ProcessManager.start(...)
  ↓
系统：子进程启动 + 日志捕获 + 端口探测
```

---

## 4. 开发规范

**以下规则必须遵守，违反即返工。**

### 4.1 命名

- ❌ 禁用无意义标识符：`a`、`b`、`temp`、`data1`、`obj`
- ✅ 函数名"见名知意"：动词 + 名词（如 `resolve_user_data_root()`）
- ✅ 布尔值以 `is_` / `has_` / `can_` / `should_` 开头
- ✅ Python snake_case，TypeScript camelCase，组件 PascalCase

### 4.2 代码质量

- 单函数 ≤ 50 行，嵌套深度 ≤ 4 层
- 一个函数只做一件事；同一逻辑出现 2 次即提取函数，3 次即提取模块
- 注释解释"为什么"而非"是什么"；公开函数必须有 docstring

### 4.3 格式

- Python：4 空格缩进，单行 ≤ 120 字符
- TypeScript：2 空格缩进，单行 ≤ 120 字符
- 提交前过格式化工具（`lint-staged` + husky 已配置）

### 4.4 系统调用与外部进程

- **Git 操作**：必须通过 `core/git_manager.py` 的 `GitManager`，不得自行拼接 `git` 命令
- **其他系统命令**（Python / pip / GPU 探测）：允许直接 `subprocess`，但必须显式设置超时、捕获 stderr、禁止用 `shell=True` 拼接外部输入
- **长驻进程**（ComfyUI 本体）：统一走 `ProcessManager`，不自行 `Popen`

> 注意：`core/` 下有十余个模块合法地 `import subprocess`，本条约束的是 **Git**，不是全面禁用 `subprocess`。

### 4.5 Git 操作

- **提交时机**：只在用户明确要求时创建提交
- **分支规则**：推送时使用新分支，不直接推 main / master
- **破坏性操作**：force push、`reset --hard`、`clean -f` 需明确授权
- **不跳过钩子**：除非用户明确要求，否则不用 `--no-verify`

### 4.6 敏感信息保护

**四条底线，不可违背：**

1. **不硬编码**：密钥、口令、私钥不得出现在源码、测试、文档、示例中
2. **不落明文**：持久化必须加密，实现见 `core/ai/secret_store.py`
3. **不写日志**：记录配置对象前必须脱敏，用 `utils/security_utils.py` 的 `sanitize_for_log()`
4. **不回传前端**：桥接层只返回掩码，用 `core/ai/models.py` 的 `to_masked_dict()`

```python
# ✅
from backend.src.utils.security_utils import sanitize_for_log
logger.info(f"配置已更新: {sanitize_for_log(config)}")

# ❌
logger.info(f"完整配置: {config}")
```

**两个同名文件，不要混用：**

| 文件 | 职责 |
|---|---|
| `backend/src/utils/security_utils.py` | 日志脱敏 `sanitize_for_log()` |
| `backend/src/core/ai/security_utils.py` | API Key 掩码 `mask_api_key()` |

**翻译服务密钥**：百度翻译的 APPID / API Key / 密钥由 `core/settings_manager.py` 调用 `core/ai/secret_store.py` 加密存储，桥接层只回传掩码（`_mask_baidu_secrets_for_frontend` / `_prepare_baidu_secrets_for_save`）。

**兼容性约束（后续容易踩到）：**

- 加密密钥是本机唯一的，换机、删除或替换密钥文件后，已存密钥**无法解密**，只能让用户重新填写
- 密钥文件属于系统级安全材料，**不随业务数据迁移或备份**（见 `core/scope/resolver.py`）
- 掩码只用于展示，任何业务逻辑不得从掩码反推明文
- 新增日志前先自查是否包含配置对象；脱敏覆盖率目前有限（见附录技术债）

### 4.7 前端 UI 复用

**同一类界面元素只允许一处实现，页面里不得重复拼装。**
判断"统一"的标准不是"用了同一个外壳"，而是**同类交互只有一处实现**。

| 元素 | 唯一实现 | 页面职责 |
|---|---|---|
| 侧栏（目录树 / 分类树 / 列表） | `components/common/SidebarShell.tsx` | 只渲染自己的列表项 |
| 树内联输入（新建 / 重命名） | `components/common/InlineEditInput.tsx` | 传入初值与回调 |
| 检索命中高亮 | `components/common/HighlightedText.tsx` | 传入命中下标 |

`SidebarShell` 负责调宽、检索、滚动（`min-h-0`）、无匹配提示，通过 render prop
把 `isVisible(id)` / `matchIndices(id)` / `clearSearch()` 交给页面。
**不要再在页面里拼 `ResizableSidebar` + 搜索框 + `ScrollArea`** —— 同一个缺陷
（宽度写死、缺 `min-h-0`、没有检索）曾因此在四个页面各出现一次。

新增侧栏时的接入方式参考 `components/workflow/WorkflowSidebar.tsx`。

### 4.8 桥接 API 领域分层（必须遵守）

**`bridge/api.py` 的 `Api` 是前端唯一入口，只负责组合与生命周期接线，不承载业务逻辑。**

- **唯一维度**：按业务能力归属划分领域，要求 MECE（一个能力只属于一个域），最多 3 层：
  `入口层（Api + bridge/routes/*_routes.py）→ 领域层（bridge/domains/*_domain.py）→ 能力组（方法）`。
  禁止在领域下再建子包。
- **入口扁平不变**：公共方法名、参数签名保持 `window.pywebview.api.<method>()` 扁平形式，
  由 `Api` 继承各领域的 `*Routes` Mixin 暴露（pywebview 按 `dir()` 扫描，继承方法同样可见）；
  领域类实例必须是 `Api` 的私有属性（`self._xxx_domain`），避免被递归暴露为嵌套命名空间。
- **`api.py` 体量约束**：只保留 `Api.__init__`（控制器/领域对象创建与注入）、`set_window` 生命周期接线、
  少量兼容属性；不得在 `api.py` 直接新增前端方法，也不得写业务分支或直接调控制器。
- **新端点流程**：先在对应领域类实现完整逻辑 → 在对应 `bridge/routes/<domain>_routes.py` 的 Mixin
  加一行 `return self._<domain>.<同名方法>(...)` → `Api` 已继承该 Mixin，无需改动 `api.py`。
- **隐蔽耦合**：依赖窗口状态、延迟进程管理器、私有 helper / 模块级缓存的逻辑，必须随状态一起迁入领域类
  或先抽成独立服务再注入，禁止把状态留在 `Api`、逻辑放进领域。
- **领域类**：依赖通过仅关键字构造函数显式注入（保留 `_xxx_controller` / `_settings_manager` 等原字段名），
  只依赖 `controllers/` 与 `core/`，不得反向导入 `Api`；领域间协作通过构造函数注入对方实例。
- **领域清单与边界规则**：以 `docs/architecture/api-domains.md` 为准（属于 A 类稳定约束，变更需同步更新）。
- **自动守卫**：`source-code/backend/tests/unit/bridge/test_domains_contract.py` 校验方法暴露完整、
  签名一致、路由单行转发、领域方法名 MECE、领域实例私有；违反即失败。

### 4.9 插件写操作与任务调度（必须遵守）

- 一切会修改插件目录或 Python 环境的插件操作（安装、更新、切换分支/版本、卸载、启用/禁用、依赖安装、修改远端地址、批量更新）必须提交到 `core/plugin/plugin_task_pool.py` 的 `PluginTaskPool`，**禁止绕过任务池直接写插件目录**。
- 同一插件按归一化 key（忽略大小写与 `.disabled` 后缀）严格 FIFO 串行，不同插件有界并发（默认 3）；旧的同步接口只做「提交 + 等待结果」的兼容包装。
- 安装引擎 `InstallationEngine` 通过 `core/marketplace/install_task_pool.py` 适配同一任务池；应用级共享实例为 `get_shared_plugin_task_pool()`。
- 任何 pip 安装（安装依赖、更新后补依赖、手动依赖安装）必须持有 `core/plugin/plugin_locks.py` 的 `PIP_INSTALL_LOCK`。
- 插件缓存写回必须用 `PluginCache.update_plugins_cache()` 原子读改写，禁止跨线程直接 `load → 改 → save`。
- 新增插件操作类桥接方法走插件域：提交 `submit_*`、队列快照 `get_plugin_tasks` / `get_install_tasks`、取消 `cancel_plugin_task`。

### 4.10 工作台跨源 iframe 能力约束（必须遵守）

- 工作台以**跨源 iframe** 直连 ComfyUI（不采用反向代理）；Chromium 会把 Permissions Policy 能力默认限制在 iframe 自身来源，缺少委派时调用直接抛策略错误（表现为按钮点了没反应），不是偶发问题。
- iframe 的 `allow` 清单唯一来源是 `frontend/src/components/workspace/WorkspaceFrame.tsx` 的 `WORKSPACE_IFRAME_ALLOW_FEATURES`，必须显式委派：`clipboard-read / clipboard-write / downloads / fullscreen / autoplay / picture-in-picture / camera / microphone / display-capture`。新增依赖受限 Web API 的插件或前端功能时，先核对该清单，并同步常量与 `frontend/src/__tests__/WorkspaceFrame.iframeCaps.test.tsx`。
- 跨源 iframe **不能靠 `allow` 解除**、只能在 Bridge 插件（`backend/src/bridge/plugins/get_plugin_content.py`）降级或回退的能力：
  - `showOpenFilePicker` / `showSaveFilePicker`：降级为 `input[type=file]` 与 Blob 下载（1.5.8 起）；
  - 无参 `window.open()`：收集 `document.write` 内容转交主窗口 `open_html_preview` 打开临时页（1.5.9 起）；
  - `showDirectoryPicker`、跨源 iframe 的 `Notification` 权限请求不可用，只能降级/回退。
- 新增降级逻辑时同步升 `BRIDGE_PLUGIN_VERSION` 并更新 `backend/tests/unit/bridge/test_bridge_plugin_content.py`；新增桥接窗口方法时同步 `docs/architecture/api-domains.md` 的方法计数与域边界说明。

---

## 5. 安全设计

### 5.1 密钥与凭据

- 存储位置：`get_data_dir("secrets")/ai_fernet.key`，首次运行自动生成，**不入库**
- AI 服务商 API Key 用该密钥加密后落盘
- 桥接层只传掩码，不传明文
- 升级加密库前必须备份密钥文件，否则旧数据可能不可读

### 5.2 本机 HTTP 服务

- 只监听回环地址（`127.0.0.1`），不对外暴露
- CORS 走白名单 `ALLOWED_CORS_ORIGINS`（`utils/http_server.py`），**禁止**改回 `CORS(app)`（等价于 `Access-Control-Allow-Origin: *`，会让任意网页读取本机文件）
- 静态文件请求必须做路径收敛校验，拒绝目录遍历

### 5.3 更新包校验

- 下载后强制 SHA256 校验（`core/updater/update_downloader.py`）
- 解压前校验路径合法性：拒绝 `..`、绝对路径、软链接逃逸
- 解压设总量与成员数上限，常量定义在 `updater/updater.py`（`MAX_TOTAL_EXTRACT_BYTES`、`MAX_ARCHIVE_MEMBERS`），**具体值以常量为准，本文不重复**

### 5.4 Git 来源

首次启动由 Bootstrap 引导获取，来源：系统 Git / 用户自定义；内置 MinGit 已于 2026-12 从仓库移除（可按需下载）。解析顺序与目录名见 `utils/paths.py` 与 `utils/git_manager.py`。

---

## 6. 测试与构建

### 6.1 测试策略

**前端**：Vitest + Testing Library

- 位置：组件同目录 `*.test.tsx`；跨组件集成用例在 `src/__tests__/`
- 环境初始化唯一入口：`src/test/setup.ts`（i18n 与 jsdom polyfill 都在这里）

**后端**：pytest + hypothesis

- CI 门禁范围是 `tests/unit/`
- `tests/` 根目录下另有若干历史测试文件，**不在门禁内**，修改相关模块时需手动运行
- 已注册标记（`--strict-markers`，未注册标记会直接报错）：`unit`、`integration`、`property`、`manual`、`diagnostic`、`slow`

**质量基线不写入本文**，需要时现场获取：

```bash
# 前端测试
cd source-code/frontend && npx vitest run --reporter=dot

# ESLint
cd source-code/frontend && npx eslint . -f compact | tail -3

# 后端单元测试
cd source-code/backend && .venv/Scripts/python.exe -m pytest tests/unit -o addopts="" -q
```

### 6.2 CI 门禁

`.github/workflows/quality.yml`：

- ✅ **阻断**：前端 `tsc --noEmit` 零错误；后端 `pytest tests/unit` 通过
- ⚠️ **报告**：ESLint、前端测试（基线未清零前 `continue-on-error`，清理到 0 后移除该开关）

### 6.3 构建与发布

```powershell
cd source-code
.\build.ps1 -Version "1.0.x"        # 版本号不带 V 前缀
```

**可用参数**：`-SkipFrontend`、`-SkipClean`、`-SkipTests`、`-VerboseOutput`

**流程**：构建前端 → `source-code/dist/` → PyInstaller 打包后端 → 合并到 `build_scripts/打包产物_<版本>/`

**前置**：`source-code/.venv` 已就绪且装了 `requirements.txt` + `pyinstaller`

**实测注意（Windows 本机）**：

1. `dist/` 文件数多时会触发 safe-delete 批量确认，先手动清空 `dist/` 再带 `-SkipClean`
2. 进程环境同时存在 `HTTPS_PROXY` / `https_proxy` 时，PowerShell 5.1 的 `env:` provider 会报重复键，需先清掉进程级变量
3. 产物 exe 带 `uac_admin`，非提权会话启动会报 `WinError 740`，无法用脚本直接验证启动
4. 顺序不能错：先改版本号再打包。`_internal/version.json` 是构建时复制的，打包后再改无效
5. 包内 `version.json` 的 `file_size` / `file_hash` 必然是**上一版**的值——压缩包无法包含自己的哈希。
   这两个字段只随 `get_local_release_info()` 用于离线展示更新日志，不影响更新检查（后者读远端），
   不要拿包内的哈希去校验下载包

**GitHub 发布顺序（决定 `version.json` 能否正确回填）**：

```bash
gh release create <tag> --draft --title "..." --notes-file <说明文件>
gh release upload <tag> <zip> --clobber
gh release edit <tag> --draft=false --latest
```

必须 **先建草稿 → 传完资产 → 再发布**。`release: published` 事件在「发布」那一刻触发，
CI 用它回写 `version.json` 的 `download_url` / `file_size` / `file_hash`；
如果先发布后上传，事件载荷里没有资产，这三个字段会被写成空值，应用内更新提示拿不到下载地址。
漏了就手动跑一次 `workflow_dispatch`（输入 tag）重跑，CI 会按 tag 调 API 取真实资产。

### 6.4 版本号管理

**唯一真源**：`source-code/comfyui_box_version.py`

**各载体书写格式不同，不要互相复制粘贴：**

| 载体 | 文件 | 格式 | 同步方式 |
|---|---|---|---|
| 真源 | `source-code/comfyui_box_version.py` | `V1.0.x`（大写 V） | 手写 |
| 根更新源 | `version.json` | `v1.0.x`（小写 v） | `scripts/sync_version.py` + CI 回填 |
| 开发副本 | `source-code/version.json` | `V1.0.x` | 手写 |
| npm 元数据 | `source-code/frontend/package.json` | `1.0.x`（无前缀） | `scripts/sync_version.py` |
| 构建文档 | `source-code/build_scripts/打包说明.md` | 不写具体版本号（运行时读取 `__version__`） | 无需同步 |

**本文不记录版本号**，因此无需同步。上表 4 处版本号载体中，`sync_version.py` 只自动覆盖 2 处（根 `version.json` 与 `package.json`），其余 2 处（`comfyui_box_version.py`、`source-code/version.json`）必须手工确认。

---

## 7. 环境管理

### 7.1 三环境

配置文件：`source-code/resource/config/deploy.json` + `deploy-{env}.json`

| 环境 | 默认端口 | 用途 | 运行数据目录 |
|---|---|---|---|
| dev | 5002 | 本地开发 | `source-code/run/dev/` |
| test | 5001 | 集成测试 | `source-code/run/test/` |
| prod | 5000 | 发布版 | 安装目录 |

> 端口以 `deploy-*.json` 的 `port` 字段为准，表中数值仅为默认值。

**判定优先级**（`core/deploy_env.py`）：`--env` 参数 → `COMFYUI_BOX_ENV` 环境变量 → `deploy.json` 的 `active_env` → 默认 dev

**数据隔离**：运行数据（日志 / 缓存 / WebView2）按环境隔离；用户数据（资产库 / 提示词 / 工作流）由用户首次启动时选择

### 7.2 开发 / 测试环境隔离红线

- **禁止**把 dev / test 实例的 userdata（`config/environments.json`、`config/workflow_config.json`、`data_spaces` 等）指向用户正在使用的真实 ComfyUI 整合包或其正式 userdata（`%LOCALAPPDATA%\Comfyui-Box\userdata`）。
- 测试必须使用独立沙盒：隔离的 ComfyUI 目录（少量代表性插件 + 工作流副本）+ 独立的用户数据副本。本地沙盒示例放在 `.workbuddy-ai/<沙盒名>`（测试结束后清理，下次按同一规则重建；用户数据副本的 `ds_legacy` 指向自身）。隔离配置示例见反馈清单「测试数据隔离整改」章节。
- 测试实例统一用 `--user-data-dir <隔离目录> --instance-name <唯一名>` 启动，验证完立即停止；不得对真实插件目录执行更新 / 备份 / 恢复，不得在真实 input / output 目录做写入或删除。
- 若测试已写入正式环境：必须在反馈文档登记影响清单（文件 / 时间 / 处理方式），能恢复的恢复，不能恢复的向用户说明。

### 7.3 核心模块

| 模块 | 位置 | 职责 |
|---|---|---|
| `EnvironmentManager` | `core/env/environment_manager.py` | ComfyUI 环境扫描、验证、启动 |
| `PluginManager` | `core/plugin/plugin_manager.py` | 插件安装、更新、启用/禁用 |
| `DependencyAnalyzer` | `core/dependency/dependency_analyzer.py` | 依赖树分析、冲突检测 |
| `ProcessManager` | `core/process_manager.py` | 子进程生命周期与日志捕获 |
| `PluginTaskPool` | `core/plugin/plugin_task_pool.py` | 统一插件任务队列（安装/更新/切换/卸载/启停/依赖/远端/批量更新的串行与并发调度） |
| `InstallationEngine` | `core/marketplace/installation_engine.py` | 插件安装执行（克隆、依赖安装、日志）；通过适配器接入统一任务池 |
| `TranslationManager` | `core/translation/translation_manager.py` | 多引擎翻译（Google / LLM / 百度翻译）与百度本地用量统计 |

**冲突分级**：`info`（无影响）/ `warning`（可能影响）/ `critical`（严重冲突），判定逻辑见 `core/dependency/conflict_detector.py`

---

## 8. 常见问题

### 8.1 启动

**前端改动后桌面窗口没变化**
原因：dev 模式下后端托管的是 `source-code/dist/`，不是 `npm run dev` 的服务。
解决：重新 `npm run build`。

**首次启动进不去主界面**
原因：缺少 `source-code/dist/`。
解决：先构建前端。

**启动即崩溃，报 `ModuleNotFoundError: distutils`**
原因：`GPUtil` 内部 `from distutils import spawn`，Python 3.12 已移除 distutils。
解决：确认 `setuptools` 已安装（已在 `requirements.txt` 中，不要手动卸载）。

**端口被占用**
原因：dev 固定 5002。
解决：关闭其他实例，或 `--env test`（5001）。

**任务栏图标显示 Python logo**
原因：pywebview 的 `edgechromium` 后端不实现 `webview.start(icon=...)`。
解决：已由 `utils/window_icon.py` 用 `SetCurrentProcessExplicitAppUserModelID` + `WM_SETICON` 补齐，在 `main.py` 中调用。**不要删除这段逻辑**。

### 8.2 构建

**打包时报大量文件待删除确认**
原因：`dist/` 项数过多触发 safe-delete。
解决：先清空 `dist/`，再带 `-SkipClean` 打包。

**打包后版本号是旧的**
原因：`_internal/version.json` 在构建时复制。
解决：改完版本号再打包。

### 8.2.1 打包后验证清单（防护方案 B/C）

新增打包产物自动验证，可提前发现资源丢失问题。

**本地验证（开发时）**：

```bash
# 打包完成后手动运行
python source-code/scripts/check_static_assets.py --packaged "build_scripts/打包产物_*/dist/Comfyui-Box/_internal"
```

**CI 自动检查**：

1. **源码检查**（每次 push）
   - `scripts/check_static_assets.py`：检查前端源码中的资源断链与孤儿文件
   - `scripts/check_spec_annotations.py`：检查 `build_exe.spec` 中的 `[必需]` 标注与 `validate_packaged_resources` 一致性

2. **必需资源清单**（发版前强制检查）

   | 资源 | 用途 | 生效点 |
   |---|---|---|
   | `resource/img/logo/icon.ico` | 窗口图标 | `main.py:1411` |
   | `resource/img/logo/favicon.ico` | 网页 favicon | `dist/index.html` |
   | `resource/config/` | 配置模板 | `core/config/` 加载 |
   | `resource/models/` | NSFW 分类器等 | `gallery/nsfw/` 加载 |
   | `dist/index.html` | 前端主入口 | WebView2 加载 |

3. **改动规则**：若需调整上表中的资源，**必须同步更新**：
   - `source-code/build_exe.spec` 的 `_datas` 中对应行的 `[必需]` 标注
   - `source-code/scripts/check_static_assets.py` 的 `validate_packaged_resources()` 函数中的 `required` 字典

4. **排查卡死问题**：若打包后应用启动卡住无任何日志，优先检查：
   - WebView2 用户数据目录是否损坏：删除 `webview2/EBWebView/` 重建
   - 打包产物资源是否齐全：运行上述验证脚本
   - 系统 WebView2 Runtime 版本：检查 Edge 浏览器版本

### 8.3 Git

**应用提示"Git 不可用"**
原因一：Bootstrap 引导未完成。
原因二：仓库内置的 `MinGit-<版本>/` 已于 2026-12 移除（原因是 `.gitignore` 的 `*.exe` 规则使克隆版缺少 `git.exe`，空壳）。
解决：按引导下载 MinGit，或在 `config/settings.json` 把 `git.mode` 改为 `system` 走系统 Git。

**Git 操作权限错误**
原因：Windows 文件权限。
解决：检查仓库目录权限，必要时以管理员身份运行。

### 8.4 日志

- 位置：`source-code/run/<env>/logs/comfyui-box_<日期时间>.log`；发布版在安装目录 `logs/`
- 级别配置：`settings.json` 的 `logging.level`，可选 `DEBUG` / `INFO`（默认）/ `WARNING` / `ERROR`

```json
{
  "logging": {
    "level": "DEBUG",
    "keepDays": 30,
    "maxFileSize": 104857600
  }
}
```

> `keepDays` 与 `maxFileSize` 的实际生效值以 `utils/logger.py` 与 settings 默认值为准。

---

## 附录

### 配套文档

| 文档 | 内容 |
|---|---|
| `docs/architecture/api-domains.md` | 桥接层领域分层（六域划分、边界规则、暂留方法、新增端点流程） |
| `source-code/backend/LOGGING_SECURITY.md` | 日志安全规范（脱敏规则细则） |
| `source-code/build_scripts/打包说明.md` | 构建流程详细说明 |
| `README.md` | 产品功能介绍 |
| `source-code/README.md` | 源码目录导航 |

> 注意：`source-code/.gitignore` 默认忽略 `*.md`（仅放行 `README.md` 与显式白名单）。新增规范文档必须先在 `.gitignore` 加 `!路径`，否则无法入库——`LOGGING_SECURITY.md` 曾因此长期游离在版本控制之外。

### 工具脚本

| 脚本 | 位置 | 用途 |
|---|---|---|
| `security_utils.py` | `backend/src/utils/` | 日志脱敏 |
| `check_log_security.py` | `source-code/scripts/` | 日志安全检查 |
| `check_static_assets.py` | `source-code/scripts/` | 资源断链、孤儿、打包产物验证（`--packaged` 检查 _internal/resource） |
| `check_spec_annotations.py` | `source-code/scripts/` | spec 注解与 validation 规则一致性检查（防止资源漂移） |
| `check_undefined_names.py` | `source-code/scripts/` | 离线未定义全局名检查（F821 等价，扫描 backend/src 与 main.py） |
| `dev_fixtures.py` | `source-code/scripts/` | dev/test 假数据生成（`list` / `seed` / `clean` / `status`） |
| `sync_version.py` | `source-code/scripts/` | 版本号同步（仅覆盖 2 处） |
| `generate_version_json.py` | `source-code/scripts/` | 生成 `version.json` |

### 已知技术债

1. **版本号同步不完整**：`sync_version.py` 只覆盖根 `version.json` 与 `package.json`，其余 3 处需手工确认
2. **桥接直调未收敛**：仍有大量页面/组件直接调用 `window.pywebview.api`，新代码应优先走 `src/api/` 封装（现状用 `grep -rc "window.pywebview.api" source-code/frontend/src` 自查）
3. **前端质量基线未清零**：ESLint 与单元测试均有存量失败，CI 处于报告模式（数值见 6.1 命令）
4. **脱敏覆盖率低**：`sanitize_for_log()` 全仓非测试调用点仅个位数；`settings_manager.py` 多个分支仍直接打印 `updates` / `settings`（自查：`grep -nE "logger\.(info|debug).*\{(updates|settings)\}" source-code/backend/src/core/settings_manager.py`）
5. **联网搜索密钥未加密**：Tavily 等搜索配置以明文 JSON 落盘（`core/ai/search/search_config.py`），待整改
6. **内置 MinGit 已移除**：`.gitignore` 的 `*.exe` 规则使克隆版缺少 `git.exe`，2026-12 起仓库不再携带 MinGit；首次启动可按引导下载或走系统 Git
7. **桥接层迁移已收口**：`api.py` 仅保留组合根与生命周期接线，前端入口在 `bridge/routes/`、实现按六域在 `bridge/domains/`（清单见 `docs/architecture/api-domains.md`）；新增功能须遵守 4.8

### 获取帮助

- GitHub Issues：https://github.com/qiqStrong/Comfyui-Box/issues
- 开发指南：本文件

---

**维护说明**：修改本文件后请更新顶部"最后核验"日期；新增任何 B / C 类信息前，先确认能否给出核实命令或唯一来源路径。
