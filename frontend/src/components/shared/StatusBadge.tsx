import type { ReactNode } from 'react'
import { cn } from '@/utils/cn'

export type StatusVariant =
  | 'default'
  | 'neutral'
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'
  | 'outline'
  | 'secondary'
  | 'destructive'

export interface StatusBadgeProps {
  variant?: StatusVariant
  children: ReactNode
  className?: string
}

const VARIANT_CLASSES: Record<StatusVariant, string> = {
  default:
    'border-indigo-200/80 bg-indigo-50/90 text-indigo-700 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300',
  neutral:
    'border-zinc-200 bg-zinc-100/90 text-zinc-700 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-zinc-300',
  secondary:
    'border-zinc-200 bg-zinc-100/90 text-zinc-700 dark:border-[#2c2f38] dark:bg-[#1b1d22] dark:text-zinc-300',
  outline:
    'border-zinc-300 bg-transparent text-zinc-700 dark:border-[#2c2f38] dark:text-zinc-300',
  success:
    'border-emerald-200/80 bg-emerald-50/90 text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300',
  warning:
    'border-amber-200/80 bg-amber-50/90 text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300',
  danger:
    'border-rose-200/80 bg-rose-50/90 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/15 dark:text-rose-300',
  destructive:
    'border-rose-200/80 bg-rose-50/90 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/15 dark:text-rose-300',
  info:
    'border-indigo-200/80 bg-indigo-50/90 text-indigo-700 dark:border-indigo-500/30 dark:bg-indigo-500/15 dark:text-indigo-300',
}

export function StatusBadge({ variant = 'neutral', children, className }: StatusBadgeProps) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide',
        VARIANT_CLASSES[variant],
        className
      )}
    >
      {children}
    </span>
  )
}
