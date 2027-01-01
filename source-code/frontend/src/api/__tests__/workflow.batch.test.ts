/**
 * workflowApi 批量操作单元测试
 *
 * 注意：`src/api/workflow.ts` 里的 `getAPI()` 是模块私有函数（未导出），
 * 无法通过 `vi.mock` 替换模块导出来注入；它直接读取 `window.pywebview.api`。
 * 因此这里通过挂载/卸载 `window.pywebview` 来控制 API 是否可用。
 */

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { workflowApi } from '../workflow'

const mockApi = {
  batch_move_workflows_to_folder: vi.fn(),
  batch_toggle_workflow_favorite: vi.fn(),
  batch_delete_workflows: vi.fn()
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const globalWindow = window as any

describe('workflowApi - 批量操作', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    globalWindow.pywebview = { api: mockApi }
  })

  afterEach(() => {
    delete globalWindow.pywebview
  })

  describe('batchMoveToFolder', () => {
    it('should call API with correct parameters', async () => {
      mockApi.batch_move_workflows_to_folder.mockResolvedValue({
        success: true,
        moved_count: 2
      })

      const result = await workflowApi.batchMoveToFolder(
        ['workflow-1', 'workflow-2'],
        'folder-1'
      )

      expect(mockApi.batch_move_workflows_to_folder).toHaveBeenCalledWith(
        ['workflow-1', 'workflow-2'],
        'folder-1'
      )
      expect(result).toEqual({ success: true, movedCount: 2 })
    })

    it('should handle null folderId', async () => {
      mockApi.batch_move_workflows_to_folder.mockResolvedValue({
        success: true,
        moved_count: 1
      })

      const result = await workflowApi.batchMoveToFolder(['workflow-1'], null)

      expect(mockApi.batch_move_workflows_to_folder).toHaveBeenCalledWith(
        ['workflow-1'],
        null
      )
      expect(result).toEqual({ success: true, movedCount: 1 })
    })

    it('should return failure on API error', async () => {
      mockApi.batch_move_workflows_to_folder.mockResolvedValue({
        success: false,
        error: '移动失败'
      })

      const result = await workflowApi.batchMoveToFolder(['workflow-1'], 'folder-1')

      expect(result).toEqual({ success: false, movedCount: 0 })
    })

    it('should return failure when API throws', async () => {
      mockApi.batch_move_workflows_to_folder.mockRejectedValue(new Error('boom'))

      const result = await workflowApi.batchMoveToFolder(['workflow-1'], 'folder-1')

      expect(result).toEqual({ success: false, movedCount: 0 })
    })

    it('should handle API not available', async () => {
      delete globalWindow.pywebview

      const result = await workflowApi.batchMoveToFolder(['workflow-1'], 'folder-1')

      expect(result).toEqual({ success: false, movedCount: 0 })
      expect(mockApi.batch_move_workflows_to_folder).not.toHaveBeenCalled()
    })
  })

  describe('batchToggleFavorite', () => {
    it('should call API with correct parameters', async () => {
      mockApi.batch_toggle_workflow_favorite.mockResolvedValue({
        success: true,
        results: { 'workflow-1': true, 'workflow-2': false }
      })

      const result = await workflowApi.batchToggleFavorite(['workflow-1', 'workflow-2'])

      expect(mockApi.batch_toggle_workflow_favorite).toHaveBeenCalledWith([
        'workflow-1',
        'workflow-2'
      ])
      expect(result).toEqual({ success: true })
    })

    it('should return failure on API error', async () => {
      mockApi.batch_toggle_workflow_favorite.mockResolvedValue({
        success: false,
        error: '切换失败'
      })

      const result = await workflowApi.batchToggleFavorite(['workflow-1'])

      expect(result).toEqual({ success: false })
    })

    it('should handle API not available', async () => {
      delete globalWindow.pywebview

      const result = await workflowApi.batchToggleFavorite(['workflow-1'])

      expect(result).toEqual({ success: false })
      expect(mockApi.batch_toggle_workflow_favorite).not.toHaveBeenCalled()
    })
  })

  describe('batchDeleteWorkflows', () => {
    it('should call API with correct parameters', async () => {
      mockApi.batch_delete_workflows.mockResolvedValue({
        success: true,
        deleted_count: 2
      })

      const result = await workflowApi.batchDeleteWorkflows(['workflow-1', 'workflow-2'])

      expect(mockApi.batch_delete_workflows).toHaveBeenCalledWith([
        'workflow-1',
        'workflow-2'
      ])
      expect(result).toEqual({ success: true, deletedCount: 2 })
    })

    it('should return failure on API error', async () => {
      mockApi.batch_delete_workflows.mockResolvedValue({
        success: false,
        error: '删除失败'
      })

      const result = await workflowApi.batchDeleteWorkflows(['workflow-1'])

      expect(result).toEqual({ success: false, deletedCount: 0 })
    })

    it('should handle API not available', async () => {
      delete globalWindow.pywebview

      const result = await workflowApi.batchDeleteWorkflows(['workflow-1'])

      expect(result).toEqual({ success: false, deletedCount: 0 })
      expect(mockApi.batch_delete_workflows).not.toHaveBeenCalled()
    })
  })
})
