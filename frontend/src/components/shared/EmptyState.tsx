import type { ReactNode } from 'react'
import { Inbox } from 'lucide-react'
import { cn } from '@/utils/cn'

export interface EmptyStateProps {
  title: string
  description?: string
  icon?: ReactNode
  action?: ReactNode
  className?: string
}

export function EmptyState({ title, description, icon, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        'flex flex-col items-center justify-center rounded-lg border border-dashed border-zinc-300/90 bg-white px-6 py-10 text-center',
        'dark:border-[#2c2f38] dark:bg-[#141519]',
        className
      )}
    >
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-zinc-100 text-zinc-500 ring-1 ring-zinc-200/80 dark:bg-[#1b1d22] dark:text-zinc-400 dark:ring-[#2c2f38]">
        {icon ?? <Inbox className="h-4 w-4" />}
      </div>
      <h4 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{title}</h4>
      {description && (
        <p className="mt-1 max-w-md text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
