/**
 * versionSpec 单元测试
 *
 * 对应缺陷：DependencyListTab 的 versionMatch 曾恒为 true，
 * 版本不满足的依赖在界面上显示成「已安装」，用户无从发现。
 */

import { describe, it, expect } from 'vitest'
import { compareVersions, isVersionSatisfied, parseVersion } from '../versionSpec'

describe('parseVersion', () => {
  it('解析纯数字版本', () => {
    expect(parseVersion('1.2.3')).toEqual({ nums: [1, 2, 3], pre: '' })
  })

  it('去掉本地版本标识', () => {
    expect(parseVersion('2.12.0+cu130')).toEqual({ nums: [2, 12, 0], pre: '' })
  })

  it('保留预发布标记', () => {
    expect(parseVersion('1.0.0rc1')).toEqual({ nums: [1, 0, 0], pre: 'rc1' })
  })

  it('容忍 v 前缀', () => {
    expect(parseVersion('v3.1.0')).toEqual({ nums: [3, 1, 0], pre: '' })
  })

  it('无法解析时返回 null', () => {
    expect(parseVersion('not-a-version')).toBeNull()
    expect(parseVersion('')).toBeNull()
  })
})

describe('compareVersions', () => {
  it('按数字段比较，缺失段补 0', () => {
    expect(compareVersions('1.2', '1.2.0')).toBe(0)
    expect(compareVersions('1.10', '1.9')).toBe(1)
    expect(compareVersions('2.0.0', '2.0.1')).toBe(-1)
  })

  it('正式版高于同号预发布版', () => {
    expect(compareVersions('1.0.0', '1.0.0rc1')).toBe(1)
    expect(compareVersions('1.0.0rc2', '1.0.0rc1')).toBe(1)
  })

  it('无法解析返回 null', () => {
    expect(compareVersions('abc', '1.0')).toBeNull()
  })
})

describe('isVersionSatisfied - 空约束', () => {
  it('空约束视为满足', () => {
    expect(isVersionSatisfied('1.0.0', '')).toBe(true)
    expect(isVersionSatisfied(null, '')).toBe(true)
  })

  it('无已安装版本但有约束时不满足', () => {
    expect(isVersionSatisfied(null, '>=1.0')).toBe(false)
    expect(isVersionSatisfied(undefined, '>=1.0')).toBe(false)
  })
})

describe('isVersionSatisfied - 比较运算符', () => {
  const cases: Array<[string, string, boolean]> = [
    ['2.0.1', '>=2.0.0', true],
    ['1.9.9', '>=2.0.0', false],
    ['2.0.0', '>2.0.0', false],
    ['2.0.1', '>2.0.0', true],
    ['2.0.0', '<=2.0.0', true],
    ['2.0.1', '<=2.0.0', false],
    ['1.9.0', '<2.0.0', true],
    ['2.0.0', '<2.0.0', false],
    ['2.0.1', '==2.0.1', true],
    ['2.0.1', '==2.0.0', false],
    ['2.0.1', '!=2.0.0', true],
    ['2.0.1', '!=2.0.1', false],
  ]

  it.each(cases)('%s 对 %s 应为 %s', (installed, spec, expected) => {
    expect(isVersionSatisfied(installed, spec)).toBe(expected)
  })
})

describe('isVersionSatisfied - 通配', () => {
  it('==1.2.* 匹配同一小版本', () => {
    expect(isVersionSatisfied('1.2.9', '==1.2.*')).toBe(true)
    expect(isVersionSatisfied('1.3.0', '==1.2.*')).toBe(false)
  })

  it('!=1.2.* 取反', () => {
    expect(isVersionSatisfied('1.2.9', '!=1.2.*')).toBe(false)
    expect(isVersionSatisfied('1.3.0', '!=1.2.*')).toBe(true)
  })
})

describe('isVersionSatisfied - 兼容发布 ~=', () => {
  it('~=1.2.3 等价于 >=1.2.3,<1.3', () => {
    expect(isVersionSatisfied('1.2.3', '~=1.2.3')).toBe(true)
    expect(isVersionSatisfied('1.2.9', '~=1.2.3')).toBe(true)
    expect(isVersionSatisfied('1.3.0', '~=1.2.3')).toBe(false)
    expect(isVersionSatisfied('1.2.2', '~=1.2.3')).toBe(false)
  })

  it('~=1.2 等价于 >=1.2,<2', () => {
    expect(isVersionSatisfied('1.9.0', '~=1.2')).toBe(true)
    expect(isVersionSatisfied('2.0.0', '~=1.2')).toBe(false)
  })
})

describe('isVersionSatisfied - 多约束', () => {
  it('逗号分隔需全部满足', () => {
    expect(isVersionSatisfied('1.5.0', '>=1.0,<2.0')).toBe(true)
    expect(isVersionSatisfied('2.1.0', '>=1.0,<2.0')).toBe(false)
    expect(isVersionSatisfied('0.9.0', '>=1.0,<2.0')).toBe(false)
  })

  it('空格分隔的复合约束', () => {
    expect(isVersionSatisfied('1.5.0', '>=1.0 <2.0')).toBe(true)
    expect(isVersionSatisfied('2.5.0', '>=1.0 <2.0')).toBe(false)
  })
})

describe('isVersionSatisfied - 非法输入', () => {
  it('无法解析的约束按不满足处理（与后端一致）', () => {
    expect(isVersionSatisfied('1.0.0', 'garbage')).toBe(false)
    expect(isVersionSatisfied('1.0.0', '>=')).toBe(false)
  })

  it('已安装版本无法解析时按不满足处理', () => {
    expect(isVersionSatisfied('weird', '>=1.0')).toBe(false)
  })
})
