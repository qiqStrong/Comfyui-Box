# 日志安全规范

## 🚨 敏感信息保护规则

### 禁止明文记录的信息

**绝对禁止**直接 `logger.info/debug` 输出以下内容：

1. **认证凭据**
   - GitHub API Token (`github.apiToken`)
   - AI 服务商 API Key (`api_key`、`apiKey`)
   - 密码 (`password`、`passwd`)
   - 私钥 (`private_key`、`secret`)

2. **完整配置对象**
   - `settings.json` 全文
   - `ai_assistant.db` 的配置表
   - 任何包含上述敏感字段的字典

3. **用户隐私**
   - 完整的文件路径（可能暴露用户名）
   - IP 地址、主机名
   - 邮箱地址

### 安全记录方式

#### ✅ 正确示例

```python
from backend.src.utils.security_utils import sanitize_for_log, mask_api_key

# 1. 记录配置变更时脱敏
config = load_config()
logger.info(f"配置已更新: {sanitize_for_log(config)}")

# 2. 只记录 ID 和元信息
logger.info(f"使用 API 配置: config_id={config_id}, provider={provider}")

# 3. 敏感字段单独掩码
logger.debug(f"GitHub Token: {mask_api_key(token)}")  # git******jEN

# 4. 只记录必要的诊断信息
logger.error(f"API 调用失败: status={status}, provider={provider}")
```

#### ❌ 错误示例

```python
# ❌ 直接输出完整配置（泄露所有 token）
logger.info(f"完整配置: {settings}")

# ❌ 直接输出包含密钥的更新
logger.info(f"更新: {updates}")  # updates 可能含 apiToken

# ❌ 在 DEBUG 级别也不能明文记录
logger.debug(f"API Key: {api_key}")  # DEBUG 也会写入日志文件

# ❌ 字符串格式化自动转换字典
logger.info(f"配置对象: {config}")  # __str__ 会展开所有字段
```

## 工具函数

### `sanitize_for_log(config: Dict) -> Dict`

**用途**：递归脱敏配置对象，返回安全副本（不修改原对象）

**掩码规则**：
- `apiToken` / `api_key` / `password` / `secret` 等 → `********`
- `host` / `customProxyUrl` → 保留前3后4：`192******1.1`

**使用场景**：
- 记录 `settings.json` 更新
- 记录 AI 配置列表
- 记录插件市场配置

```python
logger.info(f"配置已保存: {sanitize_for_log(config)}")
```

### `mask_api_key(key: str) -> str`

**用途**：单个密钥字符串掩码（保留前3后4）

**使用场景**：
- 记录单个 token 状态
- 错误日志中需要部分标识

```python
logger.debug(f"Token 验证失败: {mask_api_key(token)}")
```

## 检查清单（提交前自查）

- [ ] 所有 `logger.info/debug` 调用中，完整配置对象已用 `sanitize_for_log()` 包装
- [ ] 没有直接输出 `settings`、`config`、`api_key` 等变量
- [ ] 错误日志中只包含必要的诊断信息（状态码、Provider 名称），不含密钥
- [ ] DEBUG 级别也遵守相同规则（DEBUG 日志也会落盘）

## 现有风险点（已修复）

| 文件 | 行号 | 问题 | 修复状态 |
|---|---|---|---|
| `settings_manager.py` | 199 | 完整配置明文输出 | ✅ 已移除 |
| `config_migrator.py` | 186-187 | 补充前后完整配置 | ✅ 已移除 |

## 日志级别使用建议

- **INFO**：业务流程节点、成功/失败结果（脱敏后）
- **DEBUG**：详细诊断信息（开发调试用，仍需脱敏）
- **ERROR**：错误详情 + 堆栈（不含密钥）
- **WARNING**：潜在问题、降级操作

**原则**：任何级别都不能明文记录敏感信息，因为所有日志都会持久化到文件。
