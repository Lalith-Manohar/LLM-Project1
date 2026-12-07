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
        'flex items-center justify-center gap-2.5 py-10 text-sm font-medium text-slate-500 dark:text-slate-400',
        className
      )}
    >
      <Loader2 className="h-4 w-4 animate-spin text-blue-600 dark:text-blue-400" />
      <span>{label}</span>
    </div>
  )
}
