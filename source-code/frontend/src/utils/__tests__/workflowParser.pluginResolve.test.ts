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

const KJ_URL = 'https://github.com/kijai/ComfyUI-KJNodes'
const TOOLBOX_URL = 'https://github.com/FX-FeiHou/ComfyUI-FeiHou-Toolbox'
const EASY_H3_URL = 'https://github.com/FX-FeiHou/ComfyUI-FeiHou-Easy-H3'
const CORE_URL = 'https://github.com/comfyanonymous/ComfyUI'

const nodeTypeMap = {
  preemptionMap: {},
  rextMap: {
    // 社区反向映射可能先命中别的插件，工作流自带 cnr_id 应优先
    MiniMaxH3MemoryEfficientSageAttentionPatch: [
      'https://github.com/Newaiguy/ComfyUI-h3_sage_amd',
      KJ_URL
    ],
    MarkdownNote: ['https://github.com/xm6018924/BSAI-Qwen-Prompt-Enhancer']
  },
  patterns: [],
  pluginInfo: {
    [KJ_URL]: { name: 'ComfyUI-KJNodes', github_url: KJ_URL, node_count: 271 },
    [TOOLBOX_URL]: { name: 'ComfyUI-FeiHou-Toolbox', github_url: TOOLBOX_URL, node_count: 2 },
    [EASY_H3_URL]: { name: 'ComfyUI-FeiHou-Easy-H3', github_url: EASY_H3_URL, node_count: 10 }
  },
  localPlugins: {},
  builtinNodes: {},
  cnrIdMap: {
    'comfyui-kjnodes': KJ_URL,
    'feihou-toolbox': TOOLBOX_URL,
    'comfyui-feihou-easy-h3': EASY_H3_URL
  }
}

const localNodeMap = {
  nodes: {
    // 本地扫描只收录了部分节点，不能依赖它兜底
    RandomSeedNoise: {
      nodeType: 'RandomSeedNoise',
      githubUrl: TOOLBOX_URL,
      pluginName: 'ComfyUI-FeiHou-Toolbox'
    }
  },
  plugins: {}
}

function makeWorkflowData() {
  return {
    nodes: [
      {
        id: 1,
        type: 'GetNode',
        properties: { aux_id: 'kijai/ComfyUI-KJNodes' },
        inputs: [],
        outputs: []
      },
      {
        id: 2,
        type: 'SetNode',
        properties: { aux_id: 'kijai/ComfyUI-KJNodes' },
        inputs: [],
        outputs: []
      },
      { id: 3, type: 'Note', properties: {}, inputs: [], outputs: [] },
      { id: 4, type: 'MarkdownNote', properties: {}, inputs: [], outputs: [] },
      {
        id: 5,
        type: 'dc602dca-2389-4deb-9ca5-edf54daafb06',
        properties: { cnr_id: 'comfy-core' },
        inputs: [],
        outputs: []
      },
      {
        id: 6,
        type: 'FeiHouEasyH3RemixLoader',
        properties: { cnr_id: 'comfyui-feihou-easy-h3', aux_id: 'FX-FeiHou/ComfyUI-FeiHou-Easy-H3' },
        inputs: [],
        outputs: []
      }
    ],
    links: [],
    definitions: {
      subgraphs: [
        {
          id: 'dc602dca-2389-4deb-9ca5-edf54daafb06',
          name: 'MiniMax H3 Attentions',
          nodes: [
            {
              id: 101,
              type: 'MiniMaxH3MemoryEfficientSageAttentionPatch',
              properties: { cnr_id: 'comfyui-kjnodes' },
              inputs: [],
              outputs: []
            },
            {
              id: 102,
              type: 'MiniMaxChunkFeedForward',
              properties: { cnr_id: 'comfyui-kjnodes' },
              inputs: [],
              outputs: []
            },
            {
              id: 103,
              type: 'ModelAttentionBackend',
              properties: { cnr_id: 'comfy-core' },
              inputs: [],
              outputs: []
            }
          ]
        }
      ]
    }
  } as unknown as import('@/types/workflow').WorkflowJsonData
}

describe('workflowParser 插件归属识别', () => {
  beforeEach(() => {
    vi.resetModules()
    vi.clearAllMocks()
    getNodeTypeMap.mockResolvedValue(nodeTypeMap)
    getLocalNodeMap.mockResolvedValue({ success: true, data: localNodeMap, needs_scan: false })
    scanLocalNodes.mockResolvedValue({ success: true, pluginCount: 1, nodeCount: 1, v1Count: 1, v3Count: 0, frontendCount: 0, elapsedSeconds: 0.01 })
  })

  async function loadParser() {
    const parser = await import('@/utils/workflowParser')
    await parser.loadNodeTypeMap()
    await parser.loadLocalNodeMap(true)
    return parser
  }

  it('GetNode/SetNode 通过 aux_id 识别为 KJNodes，不产生 Unknown', async () => {
    const parser = await loadParser()
    const stats = parser.getWorkflowStats(makeWorkflowData())

    expect(stats.plugins.some((p) => p.name === 'Unknown')).toBe(false)
    expect(stats.plugins.some((p) => !p.githubUrl)).toBe(false)

    const kj = stats.plugins.find((p) => p.githubUrl === KJ_URL)
    expect(kj).toBeDefined()
    expect(kj!.name).toBe('ComfyUI-KJNodes')
    expect(kj!.nodes).toEqual(expect.arrayContaining(['GetNode', 'SetNode']))
  })

  it('子图实例展开统计内部节点，cnr_id 优先于社区反向映射', async () => {
    const parser = await loadParser()
    const stats = parser.getWorkflowStats(makeWorkflowData())

    // 顶层非虚拟：GetNode、SetNode、子图实例 + FeiHou；子图实例展开为 3 个内部节点
    expect(stats.totalNodes).toBe(6)
    expect(stats.virtualNodes).toBe(2)

    const kj = stats.plugins.find((p) => p.githubUrl === KJ_URL)!
    // 2 个 Get/Set + 子图里 2 个 MiniMax 节点
    expect(kj.count).toBe(4)
    expect(kj.nodes).toEqual(expect.arrayContaining([
      'GetNode',
      'SetNode',
      'MiniMaxH3MemoryEfficientSageAttentionPatch',
      'MiniMaxChunkFeedForward'
    ]))

    const core = stats.plugins.find((p) => p.githubUrl === CORE_URL)!
    expect(core.name).toBe('ComfyUI Core')
    expect(core.count).toBe(1)
    expect(core.nodes).toEqual(['ModelAttentionBackend'])

    // 插件节点数之和与总节点数一致
    expect(stats.plugins.reduce((sum, p) => sum + p.count, 0)).toBe(stats.totalNodes)
  })

  it('基础统计与完整统计对子图展开保持同口径', async () => {
    const parser = await loadParser()
    const basic = parser.getWorkflowBasicStats(makeWorkflowData())
    expect(basic.totalNodes).toBe(6)
    expect(basic.virtualNodes).toBe(2)
  })

  it('虚拟节点在节点图中不再被反向映射到无关插件', async () => {
    const parser = await loadParser()
    const { nodes } = parser.convertToReactFlow(makeWorkflowData())
    const note = nodes.find((n) => n.id === '4')!
    const data = note.data as { githubUrl: string; pluginName: string }
    expect(data.githubUrl).toBe('')
    expect(data.pluginName).toBe('MarkdownNote')
  })
})
