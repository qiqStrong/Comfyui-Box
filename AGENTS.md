# AGENTS.md

**本文件是本仓库对 AI 编码代理的强制指令，所有代理在开始任何工作前必须完整读取并遵守。**

> **Last verified**: 2026-11-27 | **当前版本**: V1.0.4

---

## 目录

- [项目概述](#项目概述)
- [快速开始](#快速开始)
- [架构设计](#架构设计)
- [开发规范](#开发规范)
- [安全设计](#安全设计)
- [测试与构建](#测试与构建)
- [环境管理](#环境管理)
- [常见问题](#常见问题)

---

## 项目概述

Comfyui-Box 是一个为 ComfyUI 设计的现代化管理平台（仅支持 Windows），核心目标是治理和优化 ComfyUI 生态。

### 技术栈

| 层级 | 技术选型 | 版本要求 |
|---|---|---|
| **前端** | React, TypeScript, Vite, TailwindCSS | React 19+, Node 20.19+/22.12+ |
| **后端** | Python, pywebview, Flask | Python 3.12.x, pywebview 6.x |
| **桌面** | pywebview（WebView2） | Windows 10/11 |
| **版本控制** | Git | 由应用首次启动时引导安装 |

> **注**：Git 不随应���打包，首次启动会自动下载 MinGit 或使用系统已有 Git。

### 核心功能

- 环境管理：多 ComfyUI 环境扫描、验证、启动
- 插件市场：搜索、安装、管理插件与依赖
- AI 助手：多模型支持（OpenAI、Ollama、智谱等）
- 工作流解析：导入、分析、可视化 ComfyUI 工作流
- 资产库：图片管理、NSFW 检测、批量操作

---

## 快速开始

### 开发环境要求

**Windows 系统前置**：
- .NET 8 Desktop Runtime
- Edge WebView2 Runtime  
- VC++ 2015-2022 x64 运行库

**开发工具**：
- Python 3.12.x（开发环境使用 3.12.3，3.13+ 未验证）
- Node.js 20.19+ 或 22.12+

### 首次启动

```bash
# 1. 克隆仓库
git clone https://github.com/qiqStrong/Comfyui-Box.git
cd Comfyui-Box/source-code

# 2. 安装前端依赖并构建
cd frontend
npm ci
npm run build

# 3. 安装后端依赖
cd ../backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 4. 启动应用
python main.py
```

> **重要**：首次启动前必须先构建前端（`npm run build`），否则无法进入主界面。

### 常用命令

```bash
# 前端开发
npm run dev          # 开发服务器（HMR）
npm run build        # 生产构建
npm run test         # 测试（watch 模式）
npm run lint         # 代码检查

# 后端开发  
python main.py                    # 启动应用（默认 dev 环境，端口 5002）
python main.py --env test         # 启动 test 环境（端口 5001）
python -m pytest tests/unit       # 运行单元测试

# 生产构建
cd source-code
.\build.ps1 -Version "1.0.4"
```

---

## 架构设计

### 整体架构

```
┌─────────────────────────────────────────┐
│          前端（React 19）                │
│  Pages / Components / Stores / API      │
└─────────────┬───────────────────────────┘
              │ pywebview bridge
              │ window.pywebview.api.*()
┌─────────────▼───────────────────────────┐
│       后端桥接层（bridge/api.py）        │
│            Controllers                   │
└─────────────┬───────────────────────────┘
              │
┌─────────────▼───────────────────────────┐
│         核心业务层（core/）              │
│  Env / Plugin / AI / Dependency / Cache │
└─────────────┬───────────────────────────┘
              │
┌─────────────▼───────────────────────────┐
│    系统层（File / Git / Process）        │
└─────────────────────────────────────────┘
```

### 目录结构

```
source-code/
├── frontend/              # React 前端
│   ├── src/
│   │   ├── pages/        # 页面组件
│   │   ├── components/   # UI 组件
│   │   ├── stores/       # Zustand 状态
│   │   ├── api/          # 后端桥接
│   │   └── router/       # 路由配置
│   └── dist/             # 构建产物（不入库）
│
├── backend/              # Python 后端
│   ├── src/
│   │   ├── bridge/       # 前端桥接层
│   │   ├── core/         # 核心业务
│   │   ├── utils/        # 工具函数
│   │   └── gallery/      # 资产库
│   ├── resource/         # 随包静态资源
│   └── tests/            # 测试套件
│
└── build_scripts/        # 构建脚本
```

### 数据流

**示例：启动 ComfyUI 环境**

```
用户点击"启动"
  ↓
前端: window.pywebview.api.start_comfyui(env_id)
  ↓
桥接: api.py → start_comfyui()
  ↓
业务: ProcessManager.start(python_path, comfyui_path, args)
  ↓
系统: 子进程启动，日志捕获，端口检测
```

---

## 开发规范

### 强制禁令

**以下规则必须遵守，违反即返工。**

#### 1. 命名规范
- ❌ 禁用无意义标识符：`a`, `b`, `temp`, `data1`, `obj`
- ✅ 函数名必须"见名知意"：动词 + 名词（如 `resolve_user_data_root()`）
- ✅ 布尔值以 `is_`, `has_`, `can_`, `should_` 开头
- ✅ Python 用 snake_case，TypeScript 用 camelCase，组件用 PascalCase

#### 2. 代码质量
- **长度上限**：单函数 ≤ 50 行，嵌套深度 ≤ 4 层
- **职责单一**：一个函数只做一件事
- **避免重复**：同一逻辑出现 2 次即提取函数，3 次即提取模块
- **注释要求**：解释"为什么"，而非"是什么"；公开函数必须有 docstring

#### 3. 格式规范
- Python：4 空格缩进，单行 ≤ 120 字符
- TypeScript：2 空格缩进，单行 ≤ 120 字符
- 提交前必须过格式化工具

#### 4. 路径与资源
- **静态资源**：只放在 `source-code/resource/` 下
- **Python 侧**：统一用 `paths.get_resource_*()` 获取路径
- **TypeScript 侧**：通过 `/img/*` 等 URL 引用（Vite publicDir 映射）
- **禁止**：在 `backend/`、`frontend/public/`、仓库根另立图片/模型文件

#### 5. Git 操作
- **提交时机**：只在用户明确要求时才创建提交
- **分支规则**：推送时使用新分支，不直接推到 main/master
- **避免破坏性操作**：force push、reset --hard、clean -f 需明确授权
- **不跳过钩子**：除非用户明确要求，否则不使用 `--no-verify`

#### 6. 敏感信息保护
- **禁止明文日志**：API Token、密码、私钥不得出现在日志中
- **强制使用脱敏**：记录配置对象前必须用 `sanitize_for_log()`
- **配套工具**：`backend/src/utils/security_utils.py`
- **详细规范**：见 `source-code/backend/LOGGING_SECURITY.md`

```python
# ✅ 正确示例
from backend.src.utils.security_utils import sanitize_for_log
logger.info(f"配置已更新: {sanitize_for_log(config)}")

# ❌ 错误示例
logger.info(f"完整配置: {config}")  # 会泄露所有密钥
```

---

## 安全设计

### 核心原则

1. **密钥加密存储**
   - AI 服务商 API Key 使用本机唯一 Fernet 密钥加密
   - 密钥文件：`data/secrets/ai_fernet.key`（不入库）
   - 桥接层只传掩码（`前3******后4`），不传明文

2. **本机 HTTP 服务隔离**
   - 只监听回环地址（`127.0.0.1`），不对外暴露
   - CORS 只放行 `http://127.0.0.1` 和 `http://localhost`
   - 静态文件请求拒绝目录遍历（路径收敛验证）

3. **更新包完整性校验**
   - 官方通道强制 SHA256 校验
   - 解压前验证路径合法性（拒绝 `..`, 绝对路径, 软链接逃逸）
   - 体积上限：单文件 1GB，总计 8GB，成员数 50000

### Git 操作安全

应用使用的 Git 由首次启动时 Bootstrap 引导获取：
- 自动下载 MinGit 2.53.0.2，或
- 复用用户系统已有 Git

业务代码统一通过 `GitManager` 类操作（`src/core/git_manager.py`），不直接调用 `subprocess`。

---

## 测试与构建

### 测试策略

**前端测试**：
- 框架：Vitest 4 + Testing Library
- 命令：`npm run test`（watch 模式）、`npm run test:run`（CI 一次性运行）
- 位置：组件同目录 `.test.tsx` 文件

**后端测试**：
- 框架：pytest + hypothesis
- 命令：`python -m pytest tests/unit`（单元测试）
- 标记：`@pytest.mark.unit`, `@pytest.mark.integration`, `@pytest.mark.slow`

**CI 门禁**（`.github/workflows/quality.yml`）：
- ✅ 阻断项：前端 `tsc --noEmit`（0 错误）、后端 `pytest tests/unit`（通过）
- ⚠️ 报告项：ESLint、前端测试（基线未清零前 `continue-on-error`）

### 构建与发布

#### 构建流程

```powershell
cd source-code
.\build.ps1 -Version "1.0.4"
```

**流程**：
1. 构建前端 → `source-code/dist/`
2. 打包后端 → PyInstaller 生成 exe
3. 合并产物 → `source-code/build_scripts/打包产物_<版本号>/`

**构建前置**：
- 必须先创建 `source-code/.venv` 并安装 `requirements.txt` + `pyinstaller`
- 构建脚本固定使用该虚拟环境

#### 版本号管理

**唯一来源**：`source-code/comfyui_box_version.py`（当前 `__version__ = "V1.0.4"`）

**同步规则**：发布前必须手动确保以下 6 处版本号一致：

| 载体 | 文件 | 检查方式 |
|---|---|---|
| 真源 | `source-code/comfyui_box_version.py` | 手写 |
| 根更新源 | `version.json` | 脚本 + CI 回填 |
| 开发副本 | `source-code/version.json` | 手写 |
| npm 元数据 | `source-code/frontend/package.json` | 脚本 |
| 项目指令 | `AGENTS.md` | 手写 |
| 构建文档 | `source-code/build_scripts/打包说明.md` | 手写 |

**同步工具**：`source-code/scripts/sync_version.py`（只覆盖 2/6 处，待补全）

#### 版本控制规则

**不入库的构建产物**：
- `source-code/dist/`（前端构建输出）
- `source-code/build/`、`source-code/backend/{build,dist}/`（PyInstaller 中间产物）
- `source-code/frontend/coverage/`（测试覆盖率）

**清理方式**：
```bash
git rm -r --cached <路径>  # 移出版本控制（保留本地文件）
```

> **注意**：不要使用 `git ls-files -ci --exclude-standard` 批量清理，会误删刻意跟踪的依赖文件（如 `backend/lib/webview2_netcore/*.dll`）。

---

## 环境管理

### 多环境隔离

应用支持 dev / test / prod 三种环境，配置文件：`resource/config/deploy.json` + `deploy-{env}.json`

| 环境 | 端口 | 用途 | 数据目录 |
|---|---|---|---|
| **dev** | 5002 | 本地开发 | `source-code/run/dev/` |
| **test** | 5001 | 集成测试 | `source-code/run/test/` |
| **prod** | 5000 | 发布版 | 安装目录 |

**环境判定优先级**：
1. `--env` 参数
2. `COMFYUI_BOX_ENV` 环境变量
3. `deploy.json` 的 `active_env`
4. 默认 dev

**数据隔离**：
- 运行数据（日志/缓存/WebView2）：按环境隔离（`run/<env>/`）
- 用户数据（资产库/提示词/工作流）：由用户首次启动时选择

### 依赖管理

**核心模块**：
- `EnvironmentManager`：ComfyUI 环境扫描、验证、启动
- `PluginManager`：插件安装、更新、启用/禁用
- `DependencyAnalyzer`：依赖树分析、冲突检测

**冲突分级**：
- `info`：无影响
- `warning`：可能影响
- `critical`：严重冲突

---

## 常见问题

### 开发调试

**问题**：前端改动后桌面窗口未更新  
**原因**：开发模式下后端托管的是 `source-code/dist/`  
**解决**：重新构建前端 `npm run build`

**问题**：首次启动无法进入主界面  
**原因**：缺少前端构建产物  
**解决**：先执行 `cd source-code/frontend && npm run build`

**问题**：端口被占用  
**原因**：dev 环境固定使用 5002 端口  
**解决**：检查是否有其他实例在运行，或切换到 test 环境（5001 端口）

### 日志与调试

**日志位置**：
- 开发环境：`source-code/run/<env>/logs/comfyui-box_<日期时间>.log`
- 发布版：`<安装目录>/logs/...`

**日志级别**：
- 配置位置：`settings.json` 的 `logging.level`
- 可选值：`DEBUG`, `INFO`（默认）, `WARNING`, `ERROR`
- DEBUG 级别会输出详细诊断信息（生产环境建议 INFO）

**设置日志级别**：
```json
{
  "logging": {
    "level": "DEBUG",
    "keepDays": 30,
    "maxFileSize": 104857600
  }
}
```

### Git 问题

**问题**：应用提示"Git 不可用"  
**原因**：首次启动的 Bootstrap 引导未完成  
**解决**：按照 Bootstrap 窗口提示下载 MinGit 或指定系统 Git 路径

**问题**：Git 操作权限错误  
**原因**：Windows 文件权限问题  
**解决**：检查仓库目录权限，必要时以管理员身份运行

---

## 附录

### 配套文档

- `source-code/backend/LOGGING_SECURITY.md` - 日志安全规范
- `source-code/build_scripts/打包说明.md` - 构建详细说明
- `README.md` - 产品功能介绍
- `source-code/README.md` - 源码目录导航

### 开发工具

| 工具 | 位置 | 用途 |
|---|---|---|
| `security_utils.py` | `backend/src/utils/` | 敏感信息脱敏 |
| `check_log_security.py` | `source-code/scripts/` | 日志安全检查 |
| `dev_fixtures.py` | `source-code/scripts/` | 开发假数据生成 |
| `sync_version.py` | `source-code/scripts/` | 版本号同步（部分） |

### 技术债与已知问题

1. **版本号同步机制不完整**：脚本只覆盖 2/6 处，需手工确认其余 4 处
2. **前端 API 收敛未完成**：64 处直接调用 `window.pywebview.api`，未完全封装
3. **前端代码质量**：ESLint 811 errors，测试失败率 26.6%（持续改进中）
4. **联网搜索密钥未加密**：存储为明文（待后续整改）

### 获取帮助

- GitHub Issues：https://github.com/qiqStrong/Comfyui-Box/issues
- 项目文档：仓库 README.md
- 开发指南：本文件（AGENTS.md）

---

**文档维护说明**：本文档随项目演进持续更新。修改后请更新顶部 `Last verified` 日期，并确保所有命令和路径经过实际验证。
