import { AlertTriangle } from 'lucide-react'
import { Button } from '@/components/shared/Button'
import { cn } from '@/utils/cn'

export interface ErrorStateProps {
  title?: string
  message: string
  onRetry?: () => void
  className?: string
}

export function ErrorState({
  title = 'Something went wrong',
  message,
  onRetry,
  className,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        'flex flex-col items-center justify-center rounded-lg border border-rose-200/90 bg-rose-50/70 px-6 py-8 text-center',
        'dark:border-rose-900/60 dark:bg-rose-950/25',
        className
      )}
    >
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg bg-rose-100 text-rose-600 ring-1 ring-rose-200 dark:bg-rose-900/40 dark:text-rose-400 dark:ring-rose-800/60">
        <AlertTriangle className="h-4 w-4" />
      </div>
      <h4 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{title}</h4>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-zinc-600 dark:text-zinc-300">{message}</p>
      {onRetry && (
        <div className="mt-4">
          <Button variant="outline" size="sm" onClick={onRetry}>
            Try Again
          </Button>
        </div>
      )}
    </div>
  )
}
