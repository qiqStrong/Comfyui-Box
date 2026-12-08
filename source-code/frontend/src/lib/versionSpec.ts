/**
 * PEP 440 版本约束判断（前端侧子集实现）
 *
 * 为什么需要它：依赖列表要告诉用户「装是装了，但版本不对」。
 * 之前 `versionMatch` 恒为 true，界面上永远是绿的，
 * 版本不满足的依赖只能靠用户自己去 pip list 里比对。
 *
 * 后端用 packaging 库做同一件事（core/dependency_manager.py::_check_version_match），
 * 前端不能引 Python 包，所以这里实现覆盖 requirements.txt 常见写法的子集：
 *   ==, !=, >=, <=, >, <, ~=, ===
 *   ==1.2.*  通配前缀
 *   ">=1.0,<2.0"  逗号分隔多约束（全部满足）
 *
 * 与后端保持一致的两条约定：
 * 1. 无法解析的约束按「不满足」处理——宁可提示用户更新，也不要谎报匹配。
 * 2. 空约束按「满足」处理——没有版本要求就没有不匹配这回事。
 */

interface ParsedVersion {
  /** 数字段，例如 1.2.3 → [1, 2, 3] */
  nums: number[]
  /** 预发布标记，例如 1.2.3rc1 → "rc1"；正式版为空串 */
  pre: string
}

const VERSION_PATTERN = /^v?(\d+(?:\.\d+)*)(.*)$/i

/**
 * 解析版本号。解析不出来返回 null，调用方按「不满足」处理。
 */
export function parseVersion(raw: string): ParsedVersion | null {
  if (!raw) return null

  // 去掉本地版本标识（1.2.3+cu118 的 +cu118 不参与比较）
  const cleaned = raw.trim().split('+')[0]
  const match = VERSION_PATTERN.exec(cleaned)
  if (!match) return null

  const nums = match[1].split('.').map((part) => Number.parseInt(part, 10))
  if (nums.some((n) => Number.isNaN(n))) return null

  // 1.2.3rc1 / 1.2.3.dev0 / 1.2.3.post1 都归到 pre 段做字符串比较
  const pre = match[2].replace(/^[.\-_]?/, '').toLowerCase()
  return { nums, pre }
}

/**
 * 比较两个版本，返回 -1 / 0 / 1。任一方无法解析时返回 null。
 */
export function compareVersions(left: string, right: string): number | null {
  const a = parseVersion(left)
  const b = parseVersion(right)
  if (!a || !b) return null

  const length = Math.max(a.nums.length, b.nums.length)
  for (let index = 0; index < length; index += 1) {
    const av = a.nums[index] ?? 0
    const bv = b.nums[index] ?? 0
    if (av !== bv) return av > bv ? 1 : -1
  }

  // 数字段相同：正式版高于预发布版（1.2.3 > 1.2.3rc1）
  if (a.pre === b.pre) return 0
  if (!a.pre) return 1
  if (!b.pre) return -1
  return a.pre > b.pre ? 1 : -1
}

/**
 * 通配约束（==1.2.*）是否命中。
 */
function matchesWildcard(installed: string, pattern: string): boolean {
  const prefixParts = pattern.split('.').filter((part) => part !== '*' && part !== '')
  const installedParts = installed.trim().split('+')[0].split('.')
  if (prefixParts.length > installedParts.length) return false

  return prefixParts.every((part, index) => {
    const left = Number.parseInt(part, 10)
    const right = Number.parseInt(installedParts[index], 10)
    if (Number.isNaN(left) || Number.isNaN(right)) {
      return part.toLowerCase() === installedParts[index].toLowerCase()
    }
    return left === right
  })
}

/**
 * 单条约束判断。约束非法时返回 false（与后端一致：假定需要更新）。
 */
function matchClause(installed: string, clause: string): boolean {
  const trimmed = clause.trim()
  if (!trimmed) return true

  const operatorMatch = /^(===|==|!=|>=|<=|~=|>|<)\s*(.+)$/.exec(trimmed)
  if (!operatorMatch) return false

  const operator = operatorMatch[1]
  const expected = operatorMatch[2].trim()
  if (!expected) return false

  if (operator === '===') {
    return installed.trim() === expected
  }

  if (operator === '!=') {
    if (expected.includes('*')) return !matchesWildcard(installed, expected)
    const comparison = compareVersions(installed, expected)
    return comparison === null ? false : comparison !== 0
  }

  if (operator === '==' && expected.includes('*')) {
    return matchesWildcard(installed, expected)
  }

  if (operator === '~=') {
    // ~=1.2.3 等价于 >=1.2.3 且 <1.3；~=1.2 等价于 >=1.2 且 <2
    const base = parseVersion(expected)
    if (!base) return false
    const lower = compareVersions(installed, expected)
    if (lower === null || lower < 0) return false

    const upperParts = base.nums.slice(0, Math.max(base.nums.length - 1, 1))
    upperParts[upperParts.length - 1] += 1
    const upper = upperParts.join('.')
    const upperComparison = compareVersions(installed, upper)
    return upperComparison !== null && upperComparison < 0
  }

  const comparison = compareVersions(installed, expected)
  if (comparison === null) return false

  switch (operator) {
    case '==':
      return comparison === 0
    case '>=':
      return comparison >= 0
    case '<=':
      return comparison <= 0
    case '>':
      return comparison > 0
    case '<':
      return comparison < 0
    default:
      return false
  }
}

/**
 * 判断已安装版本是否满足 requirements 风格的版本约束。
 *
 * @param installedVersion 已安装版本，例如 "2.0.1"
 * @param versionSpec 版本约束，例如 ">=2.0.0,<3.0"；空串表示无要求
 * @returns 满足返回 true；约束非法或版本无法解析返回 false
 */
export function isVersionSatisfied(installedVersion: string | null | undefined, versionSpec: string): boolean {
  const spec = (versionSpec || '').trim()
  if (!spec) return true
  if (!installedVersion) return false

  // 逗号或空格分隔的多约束，全部满足才算匹配
  const clauses = spec
    .split(',')
    .flatMap((part) => part.trim().split(/\s+(?=[<>=!~])/))
    .filter((part) => part.length > 0)

  if (clauses.length === 0) return true
  return clauses.every((clause) => matchClause(installedVersion, clause))
}
