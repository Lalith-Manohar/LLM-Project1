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
  const modelEntries = Object.entries(metrics?.models ?? {})
  const legacyEntries = Object.entries(metrics?.horizons ?? {})
  const rows =
    modelEntries.length > 0
      ? modelEntries.map(([key, entry]) => ({
          key,
          modelName: String(entry.best_metrics?.model_name ?? entry.selected_model ?? '—'),
          mae: entry.best_metrics?.mae,
          rmse: entry.best_metrics?.rmse,
          wape: entry.best_metrics?.wape,
        }))
      : legacyEntries.map(([key, row]) => ({
          key,
          modelName: String(row.model_name ?? '—'),
          mae: row.mae,
          rmse: row.rmse,
          wape: row.wape,
        }))

  const featureCols = Array.isArray(info?.feature_columns) ? info.feature_columns : []
  const activeModels = info?.active_models ? Object.entries(info.active_models) : []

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
          <div className="flex flex-wrap items-center gap-2">
            {info?.status && (
              <Badge className="border-emerald-200 bg-emerald-50 text-emerald-800">
                Status: {String(info.status)}
              </Badge>
            )}
            {info?.version && (
              <Badge className="border-indigo-200 bg-indigo-50 text-indigo-800">
                v{String(info.version)}
              </Badge>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {(metrics?.backtesting_strategy || metrics?.training_timestamp || info?.scikit_learn_version) && (
          <div className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 sm:grid-cols-3">
            <div>
              <span className="font-semibold text-slate-500">Backtesting:</span>{' '}
              {metrics?.backtesting_strategy ?? 'Chronological out-of-time'}
            </div>
            <div>
              <span className="font-semibold text-slate-500">Trained At:</span>{' '}
              {metrics?.training_timestamp ?? '—'}
            </div>
            <div>
              <span className="font-semibold text-slate-500">Runtime:</span>{' '}
              scikit-learn {info?.scikit_learn_version ?? '—'}
            </div>
          </div>
        )}

        {loading ? (
          <p className="text-sm text-slate-500">Loading model metadata and benchmark metrics...</p>
        ) : rows.length === 0 ? (
          <p className="text-sm text-slate-500">Model benchmark metadata unavailable.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Horizon</TableHead>
                <TableHead>Model</TableHead>
                <TableHead className="text-right">MAE</TableHead>
                <TableHead className="text-right">RMSE</TableHead>
                <TableHead className="text-right">WAPE (%)</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <TableRow key={row.key}>
                  <TableCell className="font-medium">{row.key}</TableCell>
                  <TableCell className="text-slate-600">{row.modelName}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMetric(row.mae)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMetric(row.rmse)}</TableCell>
                  <TableCell className="text-right tabular-nums">{fmtMetric(row.wape)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        {activeModels.length > 0 && (
          <div className="flex flex-wrap gap-2 text-xs">
            {activeModels.map(([horizonKey, estimatorName]) => (
              <span
                key={horizonKey}
                className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-slate-700"
              >
                <span className="font-semibold text-indigo-700">{horizonKey}:</span> {estimatorName}
              </span>
            ))}
          </div>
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
