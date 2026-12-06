/**
 * 树内联输入框
 *
 * 新建 / 重命名节点时嵌在树行里的输入框：Enter 提交、Esc 取消、失焦提交。
 * 目录树、分类树、文件夹树原本各写了一份一模一样的实现，统一到这里。
 */

import { useRef, useState } from 'react'
import { Input } from '@/components/ui/Input'
import { cn } from '@/lib/utils'

interface InlineEditInputProps {
  initial: string
  placeholder: string
  onCommit: (name: string) => void
  onCancel: () => void
  className?: string
}

export function InlineEditInput({
  initial,
  placeholder,
  onCommit,
  onCancel,
  className
}: InlineEditInputProps) {
  const [value, setValue] = useState(initial)
  // 失焦和回车可能同时触发，用标记保证只提交一次
  const doneRef = useRef(false)

  const commit = () => {
    if (doneRef.current) return
    doneRef.current = true
    onCommit(value.trim())
  }

  const cancel = () => {
    if (doneRef.current) return
    doneRef.current = true
    onCancel()
  }

  return (
    <Input
      autoFocus
      value={value}
      placeholder={placeholder}
      onChange={(event) => setValue(event.target.value)}
      onClick={(event) => event.stopPropagation()}
      onMouseDown={(event) => event.stopPropagation()}
      onBlur={commit}
      onKeyDown={(event) => {
        if (event.key === 'Enter') {
          event.preventDefault()
          commit()
        } else if (event.key === 'Escape') {
          event.preventDefault()
          cancel()
        }
      }}
      className={cn(
        'h-7 min-w-0 flex-1 rounded-sm border-primary/60 bg-transparent px-1.5 text-sm',
        className
      )}
    />
  )
}
