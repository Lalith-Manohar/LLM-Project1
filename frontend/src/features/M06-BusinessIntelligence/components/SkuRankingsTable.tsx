import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  TableBody,
  TableCell,
  TableElement as Table,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/shared'
import type { SkuRankingOrder, SkuRankingSortBy, SourceSkuRankingBlock } from '../types'
import { formatCurrencyAmount, formatMetricNumber } from '../utils/formatters'

interface SkuRankingsTableProps {
  blocks: SourceSkuRankingBlock[]
  lifecycleSeparationNotice?: string
  rankingOrder: SkuRankingOrder
  rankingSortBy: SkuRankingSortBy
  rankingPage: number
  isLoading: boolean
  onChangeOrder: (order: SkuRankingOrder) => void
  onChangeSortBy: (sortBy: SkuRankingSortBy) => void
  onChangePage: (page: number) => void
}

export function SkuRankingsTable({
  blocks,
  lifecycleSeparationNotice,
  rankingOrder,
  rankingSortBy,
  rankingPage,
  isLoading,
  onChangeOrder,
  onChangeSortBy,
  onChangePage,
}: SkuRankingsTableProps) {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-lg">
              SKU Velocity Leaderboard ({rankingOrder === 'top' ? 'Top Performing' : 'Slow-Moving Analysis'})
            </CardTitle>
            <CardDescription>
              {lifecycleSeparationNotice ||
                'Gross, Returns, Cancellations, and Net performance ranked per source.'}
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant={rankingOrder === 'top' ? 'default' : 'outline'}
              onClick={() => onChangeOrder('top')}
            >
              Top SKUs
            </Button>
            <Button
              type="button"
              size="sm"
              variant={rankingOrder === 'slowest' ? 'default' : 'outline'}
              onClick={() => onChangeOrder('slowest')}
            >
              Slow-Moving
            </Button>
            <select
              aria-label="Sort SKU rankings by"
              className="h-8 rounded-md border border-input bg-background px-2 text-xs font-medium"
              value={rankingSortBy}
              onChange={(e) => onChangeSortBy(e.target.value as SkuRankingSortBy)}
            >
              <option value="revenue">Sort: Revenue</option>
              <option value="quantity">Sort: Units Sold</option>
              <option value="order_count">Sort: Order Count</option>
            </select>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-6">
        {blocks.map((block) => (
          <div key={block.source_origin} className="space-y-3 border-t pt-4 first:border-t-0 first:pt-0">
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span>
                {block.label} — Median Velocity:{' '}
                <strong className="font-mono">{block.catalog_median_daily_velocity} units/day</strong>
              </span>
              <Badge variant="outline" className="font-mono">
                {block.total.toLocaleString()} SKUs • Page {block.page} / {Math.max(1, block.total_pages)}
              </Badge>
            </div>

            {block.items.length === 0 ? (
              <div className="rounded-lg border border-dashed bg-muted/40 p-6 text-center text-sm text-muted-foreground">
                {block.data_span.empty_state_reason || 'No SKU rankings match the current filters.'}
              </div>
            ) : (
              <>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead className="px-3">#</TableHead>
                      <TableHead className="px-3">SKU</TableHead>
                      <TableHead className="px-3">Description</TableHead>
                      <TableHead className="px-3 text-right whitespace-nowrap">Gross Units</TableHead>
                      <TableHead className="px-3 text-right whitespace-nowrap">Net Units</TableHead>
                      <TableHead className="px-3 text-right whitespace-nowrap">Gross Revenue</TableHead>
                      <TableHead className="px-3 text-right whitespace-nowrap">Net Revenue</TableHead>
                      <TableHead className="px-3 text-right whitespace-nowrap">Orders</TableHead>
                      <TableHead className="px-3 text-right whitespace-nowrap">Velocity/Day</TableHead>
                      <TableHead className="px-3 whitespace-nowrap">Velocity Flag</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {block.items.map((item) => (
                      <TableRow key={`${block.source_origin}-${item.stock_code}`}>
                        <TableCell className="px-3 tabular-nums">{item.rank}</TableCell>
                        <TableCell className="px-3 font-mono font-medium whitespace-nowrap">{item.stock_code}</TableCell>
                        <TableCell className="max-w-[180px] truncate px-3" title={item.description}>
                          {item.description}
                        </TableCell>
                        <TableCell className="px-3 text-right font-mono tabular-nums whitespace-nowrap">
                          {formatMetricNumber(item.gross_units, 0)}
                        </TableCell>
                        <TableCell className="px-3 text-right font-mono tabular-nums whitespace-nowrap">
                          {formatMetricNumber(item.net_units, 0)}
                        </TableCell>
                        <TableCell className="px-3 text-right font-mono tabular-nums whitespace-nowrap">
                          {formatCurrencyAmount(item.gross_revenue, block.currency)}
                        </TableCell>
                        <TableCell className="px-3 text-right font-mono tabular-nums whitespace-nowrap">
                          {formatCurrencyAmount(item.net_revenue, block.currency)}
                        </TableCell>
                        <TableCell className="px-3 text-right font-mono tabular-nums whitespace-nowrap">
                          {item.order_count.toLocaleString()}
                        </TableCell>
                        <TableCell className="px-3 text-right font-mono tabular-nums whitespace-nowrap">
                          {item.avg_daily_velocity}
                        </TableCell>
                        <TableCell className="px-3 whitespace-nowrap">
                          <Badge variant={item.is_slow_moving ? 'outline' : 'secondary'} className="whitespace-nowrap">
                            {item.is_slow_moving ? 'Slow-Moving' : 'Above Median'}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>

                {block.total_pages > 1 && (
                  <div className="flex items-center justify-between border-t pt-3">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={rankingPage <= 1 || isLoading}
                      onClick={() => onChangePage(Math.max(1, rankingPage - 1))}
                    >
                      Previous
                    </Button>
                    <span className="text-xs text-muted-foreground">
                      Page {block.page} of {block.total_pages}
                    </span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={rankingPage >= block.total_pages || isLoading}
                      onClick={() => onChangePage(Math.min(block.total_pages, rankingPage + 1))}
                    >
                      Next
                    </Button>
                  </div>
                )}
              </>
            )}
          </div>
        ))}
      </CardContent>
    </Card>
  )
}
