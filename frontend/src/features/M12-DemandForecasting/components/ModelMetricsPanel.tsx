import {
  Badge,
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
import type { ModelInfoResponse, ModelMetricsResponse } from '../types'

interface ModelMetricsPanelProps {
  metrics: ModelMetricsResponse | null
  info: ModelInfoResponse | null
  loading: boolean
}

function fmtMetric(val: unknown): string {
  const num = Number(val)
  if (!Number.isFinite(num)) return '—'
  return num.toFixed(4)
}

export function ModelMetricsPanel({ metrics, info, loading }: ModelMetricsPanelProps) {
  const horizonEntries = Object.entries(metrics?.horizons ?? {})
  const featureCols = Array.isArray(info?.feature_columns) ? info.feature_columns : []

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Model Registry &amp; Evaluation Benchmarks</CardTitle>
            <CardDescription>
              Read-only pre-trained scikit-learn pipelines (no HTTP-triggered training)
            </CardDescription>
          </div>
          {info?.version && (
            <Badge className="border-indigo-200 bg-indigo-50 text-indigo-800">
              {String(info.version)}
            </Badge>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {loading ? (
          <p className="text-sm text-slate-500">Loading model metadata and benchmark metrics...</p>
        ) : horizonEntries.length === 0 ? (
          <p className="text-sm text-slate-500">Model benchmark metadata unavailable.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Horizon</TableHead>
                <TableHead>Model</TableHead>
                <TableHead className="text-right">MAE</TableHead>
                <TableHead className="text-right">RMSE</TableHead>
                <TableHead className="text-right">WAPE</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {horizonEntries.map(([key, row]) => (
                <TableRow key={key}>
                  <TableCell className="font-medium">{key}</TableCell>
                  <TableCell className="text-slate-600">{String(row.model_name ?? '—')}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMetric(row.mae)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMetric(row.rmse)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMetric(row.wape)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {featureCols.length > 0 && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-600">
              Leakage-Free Feature Contract ({featureCols.length} columns)
            </p>
            <div className="flex flex-wrap gap-1.5">
              {featureCols.map((col) => (
                <span
                  key={col}
                  className="rounded border border-slate-200 bg-white px-2 py-0.5 font-mono text-xs text-slate-700"
                >
                  {col}
                </span>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
