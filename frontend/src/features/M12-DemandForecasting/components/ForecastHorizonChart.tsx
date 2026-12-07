import {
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
import type { HorizonPredictionDetail } from '../types'

interface ForecastHorizonChartProps {
  details: HorizonPredictionDetail[]
  stockCode: string
}

export function ForecastHorizonChart({ details, stockCode }: ForecastHorizonChartProps) {
  const maxUnits = Math.max(
    1,
    ...details.map((d) => Math.max(0, Number(d.predicted_demand) || 0))
  )

  return (
    <Card>
      <CardHeader>
        <CardTitle>Multi-Horizon Demand Forecast — {stockCode}</CardTitle>
        <CardDescription>
          Non-negative unit predictions (y&#770; &ge; 0) across selected horizons (7 / 15 / 30 / 90 days)
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-6">
        <div className="space-y-3">
          {details.map((item) => {
            const clampedUnits = Math.max(0, Number(item.predicted_demand) || 0)
            const dailyAvg = item.horizon_days > 0 ? clampedUnits / item.horizon_days : 0
            const widthPct = Math.min(100, Math.round((clampedUnits / maxUnits) * 100))
            return (
              <div key={item.horizon_days} className="space-y-1">
                <div className="flex items-center justify-between text-xs font-medium">
                  <span className="text-zinc-700 dark:text-zinc-200">
                    D_{item.horizon_days} ({item.horizon_days} days)
                  </span>
                  <span className="tabular-nums text-zinc-900 dark:text-zinc-100">
                    {clampedUnits.toLocaleString(undefined, { maximumFractionDigits: 2 })} units
                    <span className="ml-2 text-zinc-500 dark:text-zinc-400">
                      ({dailyAvg.toFixed(2)} / day)
                    </span>
                  </span>
                </div>
                <div className="h-2.5 w-full overflow-hidden rounded-full bg-zinc-200/80 dark:bg-[#23252c]">
                  <div
                    className="h-full rounded-full bg-indigo-600 transition-all duration-300 dark:bg-indigo-500"
                    style={{ width: `${Math.max(clampedUnits > 0 ? 4 : 0, widthPct)}%` }}
                  />
                </div>
              </div>
            )
          })}
        </div>

        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Horizon</TableHead>
              <TableHead>Model</TableHead>
              <TableHead className="text-right">Predicted Units (y&#770; &ge; 0)</TableHead>
              <TableHead className="text-right">Daily Average</TableHead>
              <TableHead className="text-right">WAPE (%)</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {details.map((item) => {
              const clampedUnits = Math.max(0, Number(item.predicted_demand) || 0)
              const dailyAvg = item.horizon_days > 0 ? clampedUnits / item.horizon_days : 0
              const wapeVal = item.wape !== undefined && item.wape !== null && Number.isFinite(Number(item.wape))
                ? `${Number(item.wape).toFixed(2)}%`
                : '—'
              return (
                <TableRow key={item.horizon_days}>
                  <TableCell className="font-medium">D_{item.horizon_days} ({item.horizon_days}d)</TableCell>
                  <TableCell className="text-xs text-slate-600">{item.model_name}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {clampedUnits.toLocaleString(undefined, {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                  </TableCell>
                  <TableCell className="text-right tabular-nums text-slate-600">
                    {dailyAvg.toFixed(2)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums text-slate-600">
                    {wapeVal}
                  </TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  )
}
