import { useId, type InputHTMLAttributes } from 'react'
import { cn } from '@/utils/cn'

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  error?: string
  helperText?: string
}

export function Input({ label, error, helperText, id, className, ...props }: InputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const feedbackId = error || helperText ? `${inputId}-feedback` : undefined

  return (
    <div className="space-y-1.5">
      {label && (
        <label
          htmlFor={inputId}
          className="block text-xs font-semibold tracking-wide text-slate-700 dark:text-slate-200"
        >
          {label}
        </label>
      )}
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={feedbackId}
        className={cn(
          'block w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 transition-colors duration-150',
          'dark:bg-slate-900/90 dark:text-slate-100 dark:placeholder:text-slate-500',
          'focus:outline-none focus:ring-2 focus:ring-offset-0 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:text-slate-500 dark:disabled:bg-slate-800/60',
          error
            ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-500/20 dark:border-rose-700 dark:focus:ring-rose-500/30'
            : 'border-slate-300/90 hover:border-slate-400 focus:border-blue-500 focus:ring-blue-500/20 dark:border-slate-700 dark:hover:border-slate-600 dark:focus:border-blue-400 dark:focus:ring-blue-400/25',
          className
        )}
        {...props}
      />
      {error ? (
        <p id={feedbackId} className="text-xs font-medium text-rose-600 dark:text-rose-400">{error}</p>
      ) : helperText ? (
        <p id={feedbackId} className="text-xs text-slate-500 dark:text-slate-400">{helperText}</p>
      ) : null}
    </div>
  )
}
