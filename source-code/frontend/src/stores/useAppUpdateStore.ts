/**
 * 应用更新状态管理
 * 
 * 管理应用自动更新检查和徽章显示状态
 */

import { create } from 'zustand'

interface UpdateInfo {
  currentVersion: string
  latestVersion: string
  downloadUrl: string
  releaseNotes: string
  publishedAt: string
  fileSize: number
  fileHash?: string
}

interface PartialDownloadInfo {
  hasPartial: boolean
  downloadedSize: number
  totalSize: number
  percentage: number
  versionMatch: boolean
  hashMatch: boolean
}

interface LocalFileInfo {
  exists: boolean
  filePath: string
  hashMatch: boolean
  fileSize: number
  partialDownload: PartialDownloadInfo | null
}

interface AppUpdateStore {
  hasUpdate: boolean
  updateInfo: UpdateInfo | null
  isChecking: boolean
  lastCheckTime: string | null
  hasViewed: boolean
  localFileInfo: LocalFileInfo | null

  // 后台下载状态。下载过程不再挂在某个弹框的 Promise 上，
  // 而是由这里统一持有，供根层的进度条组件渲染。
  downloadState: UpdateDownloadState
  downloadProgress: DownloadProgress
  downloadError: string | null
  isDownloadPanelDismissed: boolean

  setHasUpdate: (hasUpdate: boolean, updateInfo?: UpdateInfo | null) => void
  setChecking: (isChecking: boolean) => void
  markAsViewed: () => void
  setLocalFileInfo: (info: LocalFileInfo | null) => void
  setDownloadStatus: (status: DownloadStatusPayload) => void
  dismissDownloadPanel: () => void
  resetDownload: () => void
  reset: () => void
}

export type UpdateDownloadState = 'idle' | 'downloading' | 'ready' | 'error' | 'cancelled'

export interface DownloadProgress {
  downloaded: number
  total: number
  percentage: number
  speedBps: number
  etaSeconds: number | null
}

export interface DownloadStatusPayload {
  state?: string
  downloaded?: number
  total?: number
  percentage?: number
  speed_bps?: number
  eta_seconds?: number | null
  error?: string | null
}

const EMPTY_PROGRESS: DownloadProgress = {
  downloaded: 0,
  total: 0,
  percentage: 0,
  speedBps: 0,
  etaSeconds: null
}

/** 后端状态字符串收敛到联合类型，未知值一律当 idle，避免界面渲染出空白 */
function normalizeDownloadState(state: string | undefined): UpdateDownloadState {
  switch (state) {
    case 'downloading':
    case 'ready':
    case 'error':
    case 'cancelled':
      return state
    default:
      return 'idle'
  }
}

const isDev = import.meta.env.DEV

const DEV_UPDATE_INFO: UpdateInfo = {
  currentVersion: 'V1.0.0',
  latestVersion: 'V1.0.1',
  downloadUrl: 'https://github.com/qiqStrong/Comfyui-Box/releases/latest',
  releaseNotes: '开发环境模拟更新',
  publishedAt: new Date().toISOString(),
  fileSize: 1024 * 1024 * 50,
  fileHash: 'abc123def456'
}

const DEV_LOCAL_FILE_INFO: LocalFileInfo = {
  exists: false,
  filePath: '',
  hashMatch: false,
  fileSize: 0,
  partialDownload: null
}

export const useAppUpdateStore = create<AppUpdateStore>((set) => ({
  hasUpdate: isDev,
  updateInfo: isDev ? DEV_UPDATE_INFO : null,
  isChecking: false,
  lastCheckTime: isDev ? new Date().toISOString() : null,
  hasViewed: false,
  localFileInfo: isDev ? DEV_LOCAL_FILE_INFO : null,
  downloadState: 'idle',
  downloadProgress: { ...EMPTY_PROGRESS },
  downloadError: null,
  isDownloadPanelDismissed: false,
  
  setHasUpdate: (hasUpdate: boolean, updateInfo?: UpdateInfo | null) => {
    set((state) => {
      // 同一个版本被重复发现时（如 10 分钟定时轮询）不能把「已查看」重置，
      // 否则角标会周期性复活，而自动弹框已因版本号守卫不再触发，
      // 用户只会看到一个点不掉的提示。只有真的出现新版本号才重新提醒。
      const isSameVersion =
        hasUpdate && !!updateInfo && state.updateInfo?.latestVersion === updateInfo.latestVersion

      return {
        hasUpdate,
        updateInfo: updateInfo || null,
        lastCheckTime: new Date().toISOString(),
        hasViewed: hasUpdate ? (isSameVersion ? state.hasViewed : false) : false
      }
    })
  },
  
  setChecking: (isChecking: boolean) => {
    set({ isChecking })
  },
  
  markAsViewed: () => {
    set({ hasViewed: true })
  },
  
  setLocalFileInfo: (info: LocalFileInfo | null) => {
    set({ localFileInfo: info })
  },

  setDownloadStatus: (status: DownloadStatusPayload) => {
    set((state) => {
      const nextState = normalizeDownloadState(status.state)
      // 状态变成 downloading 时自动把「已关闭面板」复位，
      // 否则用户上次关掉面板后，这次下载就再也看不到进度了
      const shouldReopen = nextState === 'downloading' && state.downloadState !== 'downloading'

      return {
        downloadState: nextState,
        downloadProgress: {
          downloaded: status.downloaded ?? state.downloadProgress.downloaded,
          total: status.total ?? state.downloadProgress.total,
          percentage: status.percentage ?? state.downloadProgress.percentage,
          speedBps: status.speed_bps ?? state.downloadProgress.speedBps,
          etaSeconds:
            status.eta_seconds === undefined
              ? state.downloadProgress.etaSeconds
              : status.eta_seconds
        },
        downloadError: status.error ?? null,
        isDownloadPanelDismissed: shouldReopen ? false : state.isDownloadPanelDismissed
      }
    })
  },

  dismissDownloadPanel: () => {
    set({ isDownloadPanelDismissed: true })
  },

  resetDownload: () => {
    set({
      downloadState: 'idle',
      downloadProgress: { ...EMPTY_PROGRESS },
      downloadError: null,
      isDownloadPanelDismissed: false
    })
  },

  reset: () => {
    set({
      hasUpdate: false,
      updateInfo: null,
      isChecking: false,
      lastCheckTime: null,
      hasViewed: false,
      localFileInfo: null,
      downloadState: 'idle',
      downloadProgress: { ...EMPTY_PROGRESS },
      downloadError: null,
      isDownloadPanelDismissed: false
    })
  }
}))

export type { UpdateInfo, LocalFileInfo, PartialDownloadInfo }
