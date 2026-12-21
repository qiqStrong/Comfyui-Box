import { describe, it, expect, vi, beforeEach } from 'vitest'

const getNodeTypeMap = vi.fn()
const getLocalNodeMap = vi.fn()
const scanLocalNodes = vi.fn()

vi.mock('@/api/workflow', () => ({
  workflowApi: {
    getNodeTypeMap: (...args: unknown[]) => getNodeTypeMap(...args),
    getLocalNodeMap: (...args: unknown[]) => getLocalNodeMap(...args),
    scanLocalNodes: (...args: unknown[]) => scanLocalNodes(...args)
  }
}))

const emptyNodeTypeMap = {
  preemptionMap: {},
  rextMap: {},
  patterns: [],
  pluginInfo: {},
  localPlugins: {},
  builtinNodes: {},
  cnrIdMap: {}
}

const localMapData = {
  nodes: { KSampler: { nodeType: 'KSampler', githubUrl: '', pluginName: 'Core' } },
  plugins: {}
}

describe('workflowParser 按需加载节点映射', () => {
  beforeEach(() => {
    vi.resetModules()
    vi.clearAllMocks()
    getNodeTypeMap.mockResolvedValue(emptyNodeTypeMap)
    getLocalNodeMap.mockResolvedValue({ success: true, data: localMapData, needs_scan: false })
    scanLocalNodes.mockResolvedValue({ success: true, pluginCount: 1, nodeCount: 1, v1Count: 1, v3Count: 0, frontendCount: 0, elapsedSeconds: 0.1 })
  })

  it('loadNodeTypeMap 不再隐式加载本地节点映射', async () => {
    const parser = await import('@/utils/workflowParser')
    await parser.loadNodeTypeMap()

    expect(getNodeTypeMap).toHaveBeenCalledTimes(1)
    expect(getLocalNodeMap).not.toHaveBeenCalled()
    expect(parser.isNodeTypeMapReady()).toBe(true)
  })

  it('本地缓存命中时 ensureNodeMapsForAnalysis 不触发扫描', async () => {
    const parser = await import('@/utils/workflowParser')
    const result = await parser.ensureNodeMapsForAnalysis()

    expect(result).toMatchObject({ ok: true, scanned: false, stale: false })
    expect(getLocalNodeMap).toHaveBeenCalledTimes(1)
    expect(scanLocalNodes).not.toHaveBeenCalled()
    expect(parser.isLocalMapReady()).toBe(true)
  })

  it('本地缓存缺失时 ensureNodeMapsForAnalysis 显式扫描一次', async () => {
    getLocalNodeMap.mockResolvedValueOnce({ success: false, needs_scan: true, error: '尚未生成' })
    const parser = await import('@/utils/workflowParser')
    const result = await parser.ensureNodeMapsForAnalysis()

    expect(result.ok).toBe(true)
    expect(result.scanned).toBe(true)
    expect(scanLocalNodes).toHaveBeenCalledTimes(1)
    expect(scanLocalNodes).toHaveBeenCalledWith(true)
  })

  it('缓存过期时 ensureNodeMapsForAnalysis 复用旧数据并做增量扫描', async () => {
    getLocalNodeMap.mockResolvedValueOnce({ success: true, data: localMapData, needs_scan: true })
    const parser = await import('@/utils/workflowParser')
    const result = await parser.ensureNodeMapsForAnalysis()

    expect(result.ok).toBe(true)
    expect(result.scanned).toBe(true)
    expect(scanLocalNodes).toHaveBeenCalledWith(false)
  })
})
