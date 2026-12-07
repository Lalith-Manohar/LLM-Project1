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
          className="block text-xs font-medium tracking-wide text-zinc-700 dark:text-zinc-300"
        >
          {label}
        </label>
      )}
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={feedbackId}
        className={cn(
          'block h-9 w-full rounded-md border bg-white px-3 py-1.5 text-sm text-zinc-900 placeholder:text-zinc-400 transition-colors duration-150',
          'dark:bg-[#111215] dark:text-zinc-100 dark:placeholder:text-zinc-500',
          'focus:outline-none focus:ring-2 focus:ring-offset-0 disabled:cursor-not-allowed disabled:bg-zinc-50 disabled:text-zinc-500 dark:disabled:bg-[#1b1d22]',
          error
            ? 'border-rose-300 focus:border-rose-500 focus:ring-rose-500/20 dark:border-rose-700 dark:focus:ring-rose-500/30'
            : 'border-zinc-300/90 hover:border-zinc-400 focus:border-indigo-500 focus:ring-indigo-500/20 dark:border-[#2c2f38] dark:hover:border-zinc-600 dark:focus:border-indigo-400 dark:focus:ring-indigo-400/25',
          className
        )}
        {...props}
      />
      {error ? (
        <p id={feedbackId} className="text-xs font-medium text-rose-600 dark:text-rose-400">{error}</p>
      ) : helperText ? (
        <p id={feedbackId} className="text-xs text-zinc-500 dark:text-zinc-400">{helperText}</p>
      ) : null}
    </div>
  )
}
