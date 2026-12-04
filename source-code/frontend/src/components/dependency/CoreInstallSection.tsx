/**
 * 核心安装组件 - PyTorch 快速部署
 * 
 * 功能：
 * - 自动检测 CUDA 版本
 * - 查询 PyTorch 可用版本
 * - 一键安装 PyTorch
 */

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useDependencyStore } from '@/stores/useDependencyStore'
import { Button } from '@/components/ui/Button'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/Select'

export default function CoreInstallSection() {
  const { t } = useTranslation()
  const {
    cudaVersion,
    pytorchVersions,
    isExecuting,
    detectCudaVersion,
    fetchPytorchVersions,
    installPytorch,
  } = useDependencyStore()

  const [localSelectedVersion, setLocalSelectedVersion] = useState('')

  // 组件挂载时检测 CUDA 版本
  useEffect(() => {
    detectCudaVersion()
  }, [detectCudaVersion])

  // CUDA 版本检测完成后查询 PyTorch 版本
  useEffect(() => {
    if (cudaVersion) {
      fetchPytorchVersions(cudaVersion)
    }
  }, [cudaVersion, fetchPytorchVersions])

  // 处理版本选择
  const handleVersionChange = (version: string) => {
    setLocalSelectedVersion(version)
  }

  // 处理安装
  const handleInstall = () => {
    if (!localSelectedVersion) {
      return
    }
    installPytorch(localSelectedVersion, cudaVersion)
  }

  return (
    <div className="rounded-lg border border-gray-200 bg-white p-4 dark:border-dark-border dark:bg-dark-secondary">
      <h3 className="mb-4 font-semibold text-gray-900 dark:text-dark-text-primary">{t("dependency.coreInstall")} (PyTorch)</h3>
      
      <div className="space-y-4">
        {/* CUDA 版本显示 */}
        <div>
          <label className="mb-2 block text-sm text-gray-500 dark:text-dark-text-secondary">
            CUDA 版本
          </label>
          <div className="rounded bg-gray-100 px-3 py-2 text-sm text-gray-900 dark:bg-dark-tertiary dark:text-dark-text-primary">
            {cudaVersion || '检测中...'}
          </div>
        </div>

        {/* PyTorch 版本选择 */}
        <div>
          <label className="mb-2 block text-sm text-gray-500 dark:text-dark-text-secondary">
            PyTorch 版本
          </label>
          <Select
            value={localSelectedVersion}
            onValueChange={handleVersionChange}
            disabled={pytorchVersions.length === 0 || isExecuting}
          >
            <SelectTrigger>
              <SelectValue placeholder={t("common.placeholder.selectVersion")} />
            </SelectTrigger>
            <SelectContent>
              {pytorchVersions.map((version) => (
                <SelectItem key={version} value={version}>
                  {version}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {/* 安装按钮 */}
        <Button
          className="w-full"
          onClick={handleInstall}
          disabled={!localSelectedVersion || isExecuting}
        >
          {isExecuting ? '安装中...' : '安装 PyTorch'}
        </Button>

        {/* 提示信息 */}
        <p className="text-xs text-gray-500 dark:text-dark-text-secondary">
          将自动安装 PyTorch、torchvision 和 torchaudio
        </p>
      </div>
    </div>
  )
}
