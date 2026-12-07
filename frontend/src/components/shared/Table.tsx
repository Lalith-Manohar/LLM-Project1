import type { HTMLAttributes, ReactNode, TableHTMLAttributes, TdHTMLAttributes, ThHTMLAttributes } from 'react'
import { EmptyState } from '@/components/shared/EmptyState'
import { LoadingSpinner } from '@/components/shared/LoadingSpinner'
import { cn } from '@/utils/cn'

export function TableElement({ className, ...props }: TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="nx-scrollbar overflow-x-auto rounded-lg border border-zinc-200/90 bg-white shadow-card dark:border-[#23252c] dark:bg-[#141519]">
      <table className={cn('min-w-full divide-y divide-zinc-200/80 text-left text-sm dark:divide-[#23252c]', className)} {...props} />
    </div>
  )
}

export function TableHeader({ className, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
  return <thead className={cn('bg-zinc-50/90 dark:bg-[#111215]', className)} {...props} />
}

export function TableBody({ className, ...props }: HTMLAttributes<HTMLTableSectionElement>) {
  return <tbody className={cn('divide-y divide-zinc-100 bg-white dark:divide-[#23252c]/80 dark:bg-[#141519]', className)} {...props} />
}

export function TableRow({ className, ...props }: HTMLAttributes<HTMLTableRowElement>) {
  return <tr className={cn('transition-colors duration-100 hover:bg-zinc-50/90 dark:hover:bg-[#1b1d22]', className)} {...props} />
}

export function TableHead({ className, ...props }: ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cn('px-3.5 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400', className)}
      {...props}
    />
  )
}

export function TableCell({ className, ...props }: TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn('px-3.5 py-2.5 text-zinc-700 dark:text-zinc-300', className)} {...props} />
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

/**
 * Shared responsive Table primitive. Contained horizontal overflow keeps
 * wide operational tables scrollable inside their card without breaking page width.
 */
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
        'nx-scrollbar overflow-x-auto rounded-lg border border-zinc-200/90 bg-white shadow-card dark:border-[#23252c] dark:bg-[#141519]',
        className
      )}
    >
      <table className="min-w-full divide-y divide-zinc-200/80 text-left text-sm dark:divide-[#23252c]">
        <thead className="bg-zinc-50/90 dark:bg-[#111215]">
          <tr>
            {columns.map((col) => (
              <th
                key={col.key}
                className={cn(
                  'px-3.5 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400',
                  col.className
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 bg-white dark:divide-[#23252c]/80 dark:bg-[#141519]">
          {data.map((row) => (
            <tr key={getRowKey(row)} className="transition-colors duration-100 hover:bg-zinc-50/90 dark:hover:bg-[#1b1d22]">
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn('px-3.5 py-2.5 text-zinc-700 dark:text-zinc-300', col.className)}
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
