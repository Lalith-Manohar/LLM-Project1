import type { HTMLAttributes, ReactNode, TableHTMLAttributes, TdHTMLAttributes, ThHTMLAttributes } from 'react'
import { EmptyState } from '@/components/shared/EmptyState'
import { LoadingSpinner } from '@/components/shared/LoadingSpinner'
import { cn } from '@/utils/cn'

export function TableElement({ className, ...props }: TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="nx-scrollbar overflow-x-auto rounded-xl border border-slate-200/90 bg-white shadow-card dark:border-slate-800/90 dark:bg-[#111a2e]">
      <table className={cn('min-w-full divide-y divide-slate-200/90 text-left text-sm dark:divide-slate-800', className)} {...props} />
    </div>
  )
}

export function TableHeader({ className, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
  return <thead className={cn('bg-slate-50/90 dark:bg-slate-900/80', className)} {...props} />
}

export function TableBody({ className, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
  return <tbody className={cn('divide-y divide-slate-100 bg-white dark:divide-slate-800/70 dark:bg-[#111a2e]', className)} {...props} />
}

export function TableRow({ className, ...props }: HTMLAttributes<HTMLTableRowElement>) {
  return <tr className={cn('transition-colors duration-100 hover:bg-blue-50/40 dark:hover:bg-slate-800/45', className)} {...props} />
}

export function TableHead({ className, ...props }: ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cn('px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400', className)}
      {...props}
    />
  )
}

export function TableCell({ className, ...props }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn('px-4 py-3 text-slate-700 dark:text-slate-300', className)} {...props} />
}

export interface TableColumn<T> {
  key: string
  header: string
  render: (row: T) => ReactNode
  className?: string
}

export interface TableProps<T> {
  columns: TableColumn<T>[]
  data: T[]
  getRowKey: (row: T) => string | number
  loading?: boolean
  emptyTitle?: string
  emptyDescription?: string
  className?: string
}

export function Table<T>({
  columns,
  data,
  getRowKey,
  loading = false,
  emptyTitle = 'No records found',
  emptyDescription,
  className,
}: TableProps<T>) {
  if (loading) {
    return <LoadingSpinner />
  }

  if (data.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />
  }

  return (
    <div
      className={cn(
        'nx-scrollbar overflow-x-auto rounded-xl border border-slate-200/90 bg-white shadow-card dark:border-slate-800/90 dark:bg-[#111a2e]',
        className
      )}
    >
      <table className="min-w-full divide-y divide-slate-200/90 text-left text-sm dark:divide-slate-800">
        <thead className="bg-slate-50/90 dark:bg-slate-900/80">
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                className={cn(
                  'px-4 py-3 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400',
                  col.className
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/70 dark:bg-[#111a2e]">
          {data.map((row) => (
            <tr key={getRowKey(row)} className="transition-colors duration-100 hover:bg-blue-50/40 dark:hover:bg-slate-800/45">
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn('px-4 py-3 text-slate-700 dark:text-slate-300', col.className)}
                >
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
