import { Loader2 } from 'lucide-react'
import { cn } from '@/utils/cn'

export interface LoadingSpinnerProps {
  label?: string
  className?: string
}

export function LoadingSpinner({ label = 'Loading...', className }: LoadingSpinnerProps) {
  return (
    <div
      className={cn(
        'flex items-center justify-center gap-2 py-10 text-xs font-medium text-zinc-500 dark:text-zinc-400',
        className
      )}
    >
      <Loader2 className="h-4 w-4 animate-spin text-indigo-600 dark:text-indigo-400" />
      <span>{label}</span>
    </div>
  )
}
