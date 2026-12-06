/**
 * 侧栏搜索框
 *
 * 目录树 / 分类树 / 话题列表顶部统一的检索入口：左侧放大镜、右侧清空按钮、Esc 清空。
 * 抽出来是为了三处表现一致——只写一次，改一次。
 */

import { Search, X } from 'lucide-react'
import { Input } from '@/components/ui/Input'
import { Button } from '@/components/ui/Button'
import { cn } from '@/lib/utils'

interface SidebarSearchInputProps {
  value: string
  onChange: (value: string) => void
  placeholder: string
  /** 清空按钮的无障碍标签 */
  clearLabel: string
  className?: string
}

export function SidebarSearchInput({
  value,
  onChange,
  placeholder,
  clearLabel,
  className
}: SidebarSearchInputProps) {
  return (
    <div className={cn('relative', className)}>
      <Search className="pointer-events-none absolute left-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
      <Input
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && value) {
            event.stopPropagation()
            onChange('')
          }
        }}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-7 rounded-md px-7 text-xs shadow-none"
      />
      {value && (
        <Button
          type="button"
          variant="ghost"
          size="icon"
          aria-label={clearLabel}
          onClick={() => onChange('')}
          className={cn(
            'absolute right-1 top-1/2 size-5 -translate-y-1/2 rounded-sm',
            'text-muted-foreground hover:bg-surface-hover hover:text-foreground'
          )}
        >
          <X className="size-3" />
        </Button>
      )}
    </div>
  )
}
