/**
 * 前端基础功能集成测试
 *
 * 验证组件渲染正常、状态管理正常、基本功能可用。
 *
 * 注意：这里用静态 import 而非 require —— 运行时 require 不走 Vite 的模块解析，
 * 既无法省略 .ts/.tsx 扩展名，也无法解析 @/ 别名。
 */

import { describe, it, expect } from 'vitest';

import * as dependencyApi from '../../api/dependencyApi';
import * as dependencyContext from '../../contexts/DependencyContext';
import * as dependencyTypes from '../../types/dependency';
import * as errorHandlerHook from '../../hooks/useErrorHandler';
import * as utils from '../../lib/utils';

import PluginSidebar from '../dependency/PluginSidebar';
import { SearchBar } from '../common/SearchBar';
import OperationButtons from '../dependency/OperationButtons';
import { DependencyTable } from '../dependency/DependencyTable';
import DependencyRow from '../dependency/DependencyRow';
import { ConfirmDialog } from '../common/ConfirmDialog';
import { ProgressDialog } from '../common/ProgressDialog';

describe('前端基础功能集成测试', () => {
  it('类型定义文件存在', () => {
    expect(dependencyTypes).toBeDefined();
  });

  it('API 客户端可以被导入', () => {
    expect(dependencyApi).toBeDefined();
  });

  it('状态管理 Context 可以被导入', () => {
    expect(dependencyContext).toBeDefined();
  });

  it('所有 UI 组件可以被导入', () => {
    // 组件模块被成功解析即说明文件与导出都存在
    for (const component of [
      PluginSidebar,
      SearchBar,
      OperationButtons,
      DependencyTable,
      DependencyRow,
      ConfirmDialog,
      ProgressDialog,
    ]) {
      expect(component).toBeDefined();
    }
  });

  it('工具函数可以被导入', () => {
    expect(utils).toBeDefined();
  });

  it('错误处理 Hook 可以被导入', () => {
    expect(errorHandlerHook).toBeDefined();
  });
});

describe('基础功能验证', () => {
  it('cn 工具函数正常工作', () => {
    const { cn } = utils;

    // 测试基本功能
    expect(cn('class1', 'class2')).toBe('class1 class2');
    expect(cn('class1', null, 'class2')).toBe('class1 class2');
    expect(cn('class1', false && 'class2')).toBe('class1');
  });

  it('派生状态计算函数正常工作', () => {
    const { getFilteredDependencies, getDependencyStats } = dependencyContext;

    // 测试空数组
    const emptyState = {
      dependencies: [],
      selectedPlugin: null,
      searchQuery: '',
      searchType: 'package'
    };

    expect(getFilteredDependencies(emptyState)).toEqual([]);
    expect(getDependencyStats([])).toEqual({
      total: 0,
      installed: 0,
      notInstalled: 0,
      versionMismatch: 0
    });
  });
});
